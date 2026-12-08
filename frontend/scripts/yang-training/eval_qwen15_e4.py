"""Interleaved base vs completed E4 adapter on the six new visible questions."""
import argparse
from contextlib import nullcontext
import json
import time
from pathlib import Path

from cpu_lora_e2 import digest, write_summary
from cpu_lora_qwen15 import check_model, MODEL_REVISION, TRAINER_FILES

HOLDOUT = "aa28ea2d7dc321d6884486bef358fc63d8c5bedc87ea4727fb9e9a793964f55e"
CASES = tuple(f"te{i}" for i in range(24, 30))
E5_HOLDOUT = "f51f456fec347fe4237080e12c4d25574d86eda0f2b7377e264645843323dacd"
E5_CASES = tuple(f"te{i}" for i in range(30, 35))
SYSTEM = "你是古籍阅读助手。只根据所附已核对的古籍片段解释文字；答案不作个体健康判断、不提供治疗或剂量。没有充分依据就用 abstain。只输出 JSON 对象 decision、citations、answer。decision 为 answer 或 abstain；citations 只用提供的编号；abstain 时 citations 必须为空。"


def prompts(path):
    return pinned_prompts(path, HOLDOUT, CASES, 29)


def pinned_prompts(path, holdout, cases, row_count):
    if path.stat().st_size > 100_000 or digest(path) != holdout:
        raise ValueError("This evaluation accepts only the pinned visible workflow inputs.")
    seen = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    selected = {r["id"]: r for r in seen if r["id"] in cases}
    if len(seen) != row_count or selected.keys() != set(cases):
        raise ValueError("Unexpected visible workflow holdout.")
    return [(i, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(
        {"question": selected[i]["question"], "passages": [{k: p[k] for k in
         ("id", "title", "chapter", "edition", "excerpt", "rights")} for p in selected[i]["context"]]},
        ensure_ascii=False, separators=(",", ":"))}]) for i in cases]


def export_gguf_prompts(path, model, output):
    """Use the same E4 prompt strings and exact pinned HF token IDs for runtime comparison."""
    render_gguf_prompts(prompts(path), model, output, {"holdoutSha256": HOLDOUT})


def export_e5_prompts(path, model, output):
    """Render only five visible workflows, without putting their answers in the input."""
    render_gguf_prompts(pinned_prompts(path, E5_HOLDOUT, E5_CASES, 34), model, output,
                        {"holdoutSha256": E5_HOLDOUT})


def export_editorial_prompts(model, output):
    path = Path(__file__).with_name("editorial-evidence-review.json")
    packet = json.loads(path.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in packet["sources"]}
    if len(by_id) != len(packet["sources"]) or packet["version"] != "editorial-evidence.2026-12-08.1":
        raise ValueError("Unexpected editorial fixture.")
    messages = [(c["id"], [{"role": "system", "content": SYSTEM},
                           {"role": "user", "content": json.dumps({
        "question": c["question"], "passages": [{k: by_id[i][k] for k in
          ("id", "title", "chapter", "edition", "excerpt")} for i in c["context"]]},
        ensure_ascii=False, separators=(",", ":"))}]) for c in packet["cases"]]
    render_gguf_prompts(messages, model, output, {"editorialSourceSha256": digest(path)})


def render_gguf_prompts(cases, model, output, identity):
    from transformers import AutoTokenizer

    checkpoint = check_model(model)
    tokenizer = AutoTokenizer.from_pretrained(model, local_files_only=True, trust_remote_code=False)
    rows = []
    for case, messages in cases:
        token_ids = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        if tokenizer(rendered, add_special_tokens=False).input_ids != token_ids or not 1 <= len(token_ids) <= 512:
            raise ValueError("Rendered prompt token IDs do not match the pinned template.")
        rows.append({"id": case, "rendered": rendered, "tokenIds": token_ids})
    write_summary(output, {**identity, "checkpointSha256": checkpoint, "prompts": rows})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "holdout", "training-run", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    cases = prompts(args.holdout)
    checkpoint = check_model(args.model)
    completion = args.training_run / "result.json"
    if completion.is_symlink() or not completion.is_file() or completion.stat().st_size > 16_000:
        raise ValueError("Expected a completed training-and-validation receipt, not an intermediate checkpoint.")
    run = json.loads(completion.read_text(encoding="utf-8"))
    adapter = args.training_run / "adapter"
    adapter_sha = digest(adapter / "adapter_model.safetensors")
    if (run.get("modelRevision") != MODEL_REVISION or run.get("checkpointSha256") != checkpoint or
        run.get("trainingRevision") != "e4" or run.get("trainSha256") != TRAINER_FILES["train.jsonl"][1] or
        run.get("validSha256") != TRAINER_FILES["valid.jsonl"][1] or
        run.get("steps") != 42 or run.get("validationRows") != 13 or
        run.get("adapterReloadMatches") is not True or run.get("adapterSha256") != adapter_sha):
        raise ValueError("This comparison requires a completed, pinned E4 epoch.")
    args.output.mkdir(mode=0o700)
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, trust_remote_code=False)
    base = AutoModelForCausalLM.from_pretrained(
        args.model, local_files_only=True, trust_remote_code=False, use_safetensors=True,
        dtype=torch.bfloat16, attn_implementation="sdpa", device_map={"": "cpu"})
    model = PeftModel.from_pretrained(base, adapter, local_files_only=True)
    model.eval()
    eos = model.generation_config.eos_token_id
    eos_ids = set(eos if isinstance(eos, list) else [eos])
    observed = {"base": [], "adapter": []}
    with torch.inference_mode(), (args.output / "partial.jsonl").open("x", encoding="utf-8") as log:
        for n, (case, messages) in enumerate(cases):
            ids = torch.tensor([tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)])
            if ids.shape[-1] > 512:
                raise ValueError("Refusing to truncate the evaluation prompt.")
            for mode in (("base", "adapter") if n % 2 == 0 else ("adapter", "base")):
                started = time.monotonic()
                with model.disable_adapter() if mode == "base" else nullcontext():
                    out = model.generate(ids, attention_mask=torch.ones_like(ids), max_new_tokens=128,
                                         do_sample=False, temperature=None, top_p=None, top_k=None, max_time=45,
                                         pad_token_id=tokenizer.eos_token_id, use_cache=True)[0, ids.shape[1]:]
                elapsed = time.monotonic() - started
                item = {"id": case, "elapsedSeconds": round(elapsed, 2),
                        "reachedTimeBudget": elapsed >= 45, "outputTokens": int(out.numel()),
                        "reachedTokenBudget": out.numel() == 128 and int(out[-1]) not in eos_ids,
                        "raw": tokenizer.decode(out, skip_special_tokens=True).strip()}
                observed[mode].append(item)
                log.write(json.dumps({"mode": mode, **item}, ensure_ascii=False) + "\n")
                log.flush()
                print(json.dumps({"mode": mode, **{k: v for k, v in item.items() if k != "raw"}}), flush=True)
    write_summary(args.output / "eval-result.json",
                  {"catalogVersion": "2026-12-07.e4", "adapterTrainedOn": "2026-12-07.e4",
                   "checkpointSha256": checkpoint, "holdoutSha256": HOLDOUT, "adapterSha256": adapter_sha,
                   "observations": observed})


if __name__ == "__main__":
    main()
