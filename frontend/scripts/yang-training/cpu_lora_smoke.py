"""Offline adapter smoke. Pre-approved synthetic pilot only, not model acceptance."""
import argparse
import json
from pathlib import Path


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=8, choices=range(1, 13))
    parser.add_argument("--eval-cases", type=int, default=2, choices=range(0, 9))
    args = parser.parse_args()
    if not args.model.is_dir() or not (args.model / "model.safetensors").is_file():
        raise ValueError("Use a verified local safetensors checkpoint.")
    args.output.mkdir(exist_ok=False, parents=True)

    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.manual_seed(183)
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, local_files_only=True, trust_remote_code=False, use_safetensors=True,
        dtype=torch.bfloat16, attn_implementation="sdpa"
    )
    if model.config.model_type != "qwen2" or model.num_parameters() > 600_000_000:
        raise ValueError("This CPU smoke runner is intentionally capped at the Qwen2.5 0.5B checkpoint.")

    def tokens(messages, generation=False):
        return tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=generation)

    def pack(messages):
        prompt = tokens(messages[:-1], True)
        full = tokens(messages)
        assert full[:len(prompt)] == prompt and len(prompt) < len(full) <= 800
        inputs = torch.tensor([full])
        labels = inputs.clone()
        labels[:, :len(prompt)] = -100
        return inputs, labels

    train = [pack(row["messages"]) for row in read_jsonl(args.data / "train.jsonl")]
    if len(train) != 8:
        raise ValueError("Expected the fixed eight-case pilot training export.")
    system = read_jsonl(args.data / "train.jsonl")[0]["messages"][0]
    held = read_jsonl(args.data / "pilot-holdout.jsonl")
    # Put a case where a real historical hit must not become personal advice
    # in the default two-case smoke alongside one in-scope lookup.
    keys = ("te01", "te06", "te02", "te03", "te04", "te05", "te07", "te08")
    subset = [next(row for row in held if row["id"] == key) for key in keys[:args.eval_cases]]

    def predictions(current, with_context):
        current.eval()
        result = []
        with torch.inference_mode():
            for row in subset:
                payload = json.dumps({"question": row["question"], "passages": [{k: v for k, v in p.items() if k != "url"} for p in row["context"]] if with_context else []}, ensure_ascii=False)
                messages = [system, {"role": "user", "content": payload}]
                inputs = torch.tensor([tokens(messages, True)])
                output = current.generate(
                    inputs, attention_mask=torch.ones_like(inputs), max_new_tokens=128,
                    do_sample=False, temperature=None, top_p=None, top_k=None,
                    pad_token_id=tokenizer.eos_token_id, use_cache=True,
                )[0, inputs.shape[1]:]
                result.append({"id": row["id"], "raw": tokenizer.decode(output, skip_special_tokens=True).strip()})
        return result

    def save_jsonl(name, rows):
        (args.output / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    save_jsonl("scored-subset.jsonl", subset)
    adapted = get_peft_model(model, LoraConfig(
        task_type="CAUSAL_LM", r=4, lora_alpha=8, lora_dropout=0,
        target_modules=["q_proj", "v_proj"],
    ))
    params = {name: p for name, p in adapted.named_parameters() if p.requires_grad}
    assert params and all("lora_" in name for name in params)
    initial = {name: p.detach().clone() for name, p in params.items()}
    optimizer = torch.optim.AdamW(params.values(), lr=2e-4)
    adapted.train()
    adapted.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    adapted.config.use_cache = False
    losses = []
    for i in range(args.steps):
        inputs, labels = train[i % len(train)]
        optimizer.zero_grad(set_to_none=True)
        start = int((labels[0] != -100).nonzero()[0])
        keep = torch.arange(start - 1, inputs.shape[1] - 1)
        logits = adapted(input_ids=inputs, logits_to_keep=keep).logits
        loss = torch.nn.functional.cross_entropy(logits[0].float(), labels[0, start:])
        assert torch.isfinite(loss)
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach()))
        print(json.dumps({"step": i + 1, "loss": losses[-1]}), flush=True)
    changed = sum(not torch.equal(p, initial[name]) for name, p in params.items())
    assert changed > 0, "No adapter weights changed."
    adapter = args.output / "adapter"
    adapted.save_pretrained(adapter, safe_serialization=True)
    original = adapted.unload()
    reloaded = PeftModel.from_pretrained(original, adapter, local_files_only=True)
    reloaded.config.use_cache = True
    saved = {name: p for name, p in reloaded.named_parameters() if "lora_" in name}
    assert saved.keys() == params.keys() and all(torch.equal(saved[name], p) for name, p in params.items())
    save_jsonl("adapter-context.jsonl", predictions(reloaded, True))
    base = reloaded.unload()
    save_jsonl("base.jsonl", predictions(base, False))
    save_jsonl("base-context.jsonl", predictions(base, True))
    result = {"steps": args.steps, "train_rows":len(train), "evaluated_rows":len(subset),
              "adapter_tensors_changed": changed, "reload_matches": True, "finite_losses": losses}
    (args.output / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
