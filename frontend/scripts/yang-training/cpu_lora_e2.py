"""Offline 0.5B E2 experiment. Train and evaluate in separate invocations."""
import argparse
import hashlib
import json
import random
import time
from pathlib import Path

CHECKPOINT = "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe"
MODEL_FILES = {
    "model.safetensors": CHECKPOINT,
    "config.json": "18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45",
    "tokenizer.json": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "tokenizer_config.json": "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
    "generation_config.json": "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6",
}
TRAIN = "ceb99838f74e2b63d6b6c3cbf6b72e359940d5a68b23a1531daf4ab7ef7864ce"
VALID = "a226e80f846d8cb22c2dd27ef318811b06eda03130e10b9ceafa239e6a8f5b37"
HOLDOUT = "7b04da6cf2d3dfe53dc843881238567cbc6c63dc6ac79c23a5a44576581812ba"
VERSION = "2026-12-07.e2"
SEED = 183
CASES = ("te12", "te15", "te14", "te17")
E3_HOLDOUT = "0ac17b17c696b9650fe80edcfa50b3900b5a1682c67620e194dacc968d8b56e1"
EVAL_PLANS = {
    "e2": (VERSION, HOLDOUT, 17, CASES),
    "e3": ("2026-12-07.e3", E3_HOLDOUT, 23, ("te18", "te19", "te20", "te21", "te22", "te23")),
}


def digest(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("Expected a local, regular file.")
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def checked_rows(path, fingerprint, count):
    if path.stat().st_size > 50_000 or digest(path) != fingerprint:
        raise ValueError("Dataset does not match the reviewed E2 inputs.")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if len(rows) != count:
        raise ValueError("Unexpected count.")
    return rows


def read_trainer(path):
    if path.is_symlink() or sorted(p.name for p in path.iterdir()) != ["train.jsonl", "valid.jsonl"]:
        raise ValueError("Pass the verified trainer-only directory; no held-out files are allowed.")
    return checked_rows(path / "train.jsonl", TRAIN, 21), checked_rows(path / "valid.jsonl", VALID, 6)


def load_local_model(path):
    for name, expected in MODEL_FILES.items():
        if digest(path / name) != expected:
            raise ValueError(f"Expected the pinned 0.5B model asset: {name}")
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.manual_seed(SEED)
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        path, local_files_only=True, trust_remote_code=False, use_safetensors=True,
        dtype=torch.bfloat16, attn_implementation="sdpa")
    if model.config.model_type != "qwen2" or model.num_parameters() > 600_000_000:
        raise ValueError("CPU experiment limited to pinned 0.5B.")
    return torch, model, tokenizer


def epoch_order(count):
    order = list(range(count))
    random.Random(SEED).shuffle(order)
    return order


def write_summary(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.write("\n")


def train(args):
    started = time.monotonic()
    train_rows, valid_rows = read_trainer(args.data)
    args.output.mkdir(mode=0o700)
    torch, model, tokenizer = load_local_model(args.model)
    from peft import LoraConfig, PeftModel, get_peft_model

    def pack(messages):
        prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=True, add_generation_prompt=True)
        full = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False)
        assert full[:len(prompt)] == prompt and len(prompt) < len(full) <= 800
        return torch.tensor([full]), len(prompt)

    train_items = [pack(row["messages"]) for row in train_rows]
    valid_items = [pack(row["messages"]) for row in valid_rows]
    adapted = get_peft_model(model, LoraConfig(task_type="CAUSAL_LM", r=4, lora_alpha=8,
                                               lora_dropout=0, target_modules=["q_proj", "v_proj"]))
    params = {name: p for name, p in adapted.named_parameters() if p.requires_grad}
    assert params and all("lora_" in name for name in params)
    initial = {name: p.detach().clone() for name, p in params.items()}
    optimizer = torch.optim.AdamW(params.values(), lr=2e-4)
    adapted.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    adapted.config.use_cache = False

    def objective(item):
        inputs, start = item
        keep = torch.arange(start-1, inputs.shape[1]-1)
        logits = adapted(input_ids=inputs, logits_to_keep=keep).logits
        return torch.nn.functional.cross_entropy(logits[0].float(), inputs[0, start:])

    def validation():
        adapted.eval()
        with torch.inference_mode():
            losses = [float(objective(item)) for item in valid_items]
        assert all(value >= 0 and value < float("inf") for value in losses)
        return sum(losses)/len(losses)

    before = validation()
    adapted.train()
    order = epoch_order(len(train_items))
    losses = []
    for step, index in enumerate(order, 1):
        optimizer.zero_grad(set_to_none=True)
        loss = objective(train_items[index])
        assert torch.isfinite(loss)
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach()))
        print(json.dumps({"step":step,"rowIndex":index,"loss":losses[-1]}), flush=True)
    after = validation()
    changed = sum(not torch.equal(p, initial[name]) for name, p in params.items())
    assert changed
    adapter = args.output / "adapter"
    adapted.save_pretrained(adapter, safe_serialization=True)
    original = adapted.unload()
    reloaded = PeftModel.from_pretrained(original, adapter, local_files_only=True)
    saved = {name: p for name, p in reloaded.named_parameters() if "lora_" in name}
    assert saved.keys() == params.keys() and all(torch.equal(saved[name], p) for name, p in params.items())
    result = {"catalogVersion":VERSION,"checkpointSha256":CHECKPOINT,"trainSha256":TRAIN,"validSha256":VALID,
              "seed":SEED,"steps":len(order),"epochOrder":order,"losses":losses,
              "meanValidationLossBefore":before,"meanValidationLossAfter":after,
              "adapterTensorsChanged":changed,"adapterReloadMatches":True,
              "adapterSha256":digest(adapter/"adapter_model.safetensors"),
              "elapsedSeconds":round(time.monotonic()-started,2)}
    write_summary(args.output/"train-result.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("losses","epochOrder")}),flush=True)


def evaluate(args):
    from peft import PeftModel
    eval_version, fingerprint, count, chosen = EVAL_PLANS[args.revision]
    held = checked_rows(args.holdout, fingerprint, count)
    subset = [{"id":row["id"],"question":row["question"],"context":row["context"]} for row in held if row["id"] in chosen]
    assert len(subset) == len(chosen)
    run = json.loads((args.adapter.parent / "train-result.json").read_text(encoding="utf-8"))
    if (run.get("checkpointSha256") != CHECKPOINT or run.get("trainSha256") != TRAIN or
            run.get("adapterSha256") != digest(args.adapter / "adapter_model.safetensors")):
        raise ValueError("Adapter does not match the completed E2 training record.")
    args.output.mkdir(mode=0o700)
    torch, model, tokenizer = load_local_model(args.model)
    # Exact role prompt matches the pinned training JSONL. No expected answer
    # or expected citation ID is put in user payloads.
    system = {"role":"system","content":"你是古籍阅读助手。只根据所附已核对的古籍片段解释文字；答案不作个体健康判断、不提供治疗或剂量。没有充分依据就用 abstain。只输出 JSON 对象 decision、citations、answer。decision 为 answer 或 abstain；citations 只用提供的编号；abstain 时 citations 必须为空。"}
    observed = {}
    for mode in ("base","adapter"):
        if mode == "adapter":
            model = PeftModel.from_pretrained(model, args.adapter, local_files_only=True)
        model.eval()
        outputs = []
        with torch.inference_mode():
            for row in subset:
                passages = [{k:v for k,v in p.items() if k!="url"} for p in row["context"]]
                messages = [system,{"role":"user","content":json.dumps({"question":row["question"],"passages":passages},ensure_ascii=False,separators=(",",":"))}]
                ids = torch.tensor([tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True)])
                started = time.monotonic()
                out = model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=128,
                                     do_sample=False,temperature=None,top_p=None,top_k=None,max_time=45,
                                     pad_token_id=tokenizer.eos_token_id,use_cache=True)[0,ids.shape[1]:]
                seconds = time.monotonic()-started
                raw = tokenizer.decode(out,skip_special_tokens=True).strip()
                outputs.append({"id":row["id"],"raw":raw,"elapsedSeconds":round(seconds,2),
                                "reachedTimeBudget":seconds>=45,"outputTokens":int(out.numel())})
                print(json.dumps({"mode":mode,"case":row["id"],"elapsedSeconds":round(seconds,2)}),flush=True)
        observed[mode] = outputs
    write_summary(args.output/"eval-result.json",{"catalogVersion":eval_version,"adapterTrainedOn":VERSION,
                  "checkpointSha256":CHECKPOINT,"holdoutSha256":fingerprint,
                  "adapterSha256":run["adapterSha256"],"observations":observed})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command",required=True)
    t = commands.add_parser("train")
    t.add_argument("--data",required=True,type=Path)
    e = commands.add_parser("eval")
    e.add_argument("--holdout",required=True,type=Path)
    e.add_argument("--adapter",required=True,type=Path)
    e.add_argument("--revision",choices=EVAL_PLANS,default="e2",help="E2 or new E3 holdout; adapter remains E2.")
    for command in (t,e):
        command.add_argument("--model",required=True,type=Path)
        command.add_argument("--output",required=True,type=Path)
    args = p.parse_args()
    (train if args.command=="train" else evaluate)(args)


if __name__ == "__main__":
    main()
