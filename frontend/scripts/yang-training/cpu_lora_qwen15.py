"""Bounded offline BF16 LoRA feasibility. Not an accuracy or safety evaluation."""
import argparse
import json
import math
import random
import resource
import time
from pathlib import Path

from cpu_lora_e2 import digest, write_summary

HERE = Path(__file__).parent
MODEL_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
SEED = 183
LAYERS = (25, 26, 27)
TRAINER_FILES = {
    "train.jsonl": (42, "0b8f2c162cab66840334d575c119c91db051ece14f1ed9ccb850ddd5818b5315"),
    "valid.jsonl": (13, "56591c47a76c80dbbaeef24ada9e6264c68af24f95442836291aaa0fb6a6d385"),
}


def read_trainer(path):
    if path.is_symlink() or sorted(p.name for p in path.iterdir()) != sorted(TRAINER_FILES):
        raise ValueError("Expected the exact E4 trainer directory, without holdout or other files.")
    splits = {}
    for name, (count, fingerprint) in TRAINER_FILES.items():
        p = path / name
        if p.stat().st_size > 100_000 or digest(p) != fingerprint:
            raise ValueError(f"E4 input mismatch: {name}")
        rows = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
        if len(rows) != count:
            raise ValueError(f"E4 count mismatch: {name}")
        splits[name] = rows
    return splits["train.jsonl"], splits["valid.jsonl"]


def check_model(path):
    assets = json.loads((HERE / "qwen15-hf-assets.json").read_text(encoding="utf-8"))
    if path.is_symlink() or assets["revision"] != MODEL_REVISION:
        raise ValueError("Expected the pinned Qwen 1.5B local assets.")
    for name, fingerprint in assets["sha256"].items():
        if digest(path / name) != fingerprint:
            raise ValueError(f"Model asset mismatch: {name}")
    if (path / "model.safetensors").stat().st_size != assets["weightsBytes"]:
        raise ValueError("Model weight size mismatch.")
    return assets["sha256"]["model.safetensors"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("model", "data", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--steps", type=int, default=2, choices=(1, 2, 6, 42))
    parser.add_argument("--smoke-validation", action="store_true",
                        help="Measure a fixed 3-row subset of validation; forbidden for a full epoch.")
    parser.add_argument("--checkpointed-steps", type=int, choices=range(1, 43), metavar="N",
                        help="Train at most N additional steps, saving optimizer + adapter after each. No validation in this mode.")
    parser.add_argument("--finalize-to", type=Path,
                        help="Separately validate a complete checkpointed epoch and write a new completed receipt.")
    parser.add_argument("--validation-progress", type=Path,
                        help="Persist verified per-row validation pairs outside the training directory.")
    args = parser.parse_args()
    if args.validation_progress is not None and args.finalize_to is None:
        parser.error("Validation progress is only used with --finalize-to.")
    if args.finalize_to is not None:
        if args.checkpointed_steps is not None or args.smoke_validation or args.steps != 42:
            parser.error("Finalization takes a completed fixed epoch, not smoke or checkpointed mode.")
        from resume_qwen15 import latest

        folder = args.output / "checkpoints"
        if args.output.is_symlink() or folder.is_symlink() or not folder.is_dir() or latest(folder)[0] != 42:
            parser.error("Finalization requires all 42 durable checkpoints.")
        run, out = args.output.resolve(), args.finalize_to.resolve()
        if run in out.parents:
            parser.error("Validated output must not be written under the training run.")
        if args.validation_progress is not None:
            progress = args.validation_progress.resolve()
            if progress in (run, out) or run in progress.parents or out in progress.parents:
                parser.error("Validation progress belongs in its own directory.")
        if args.finalize_to.exists() or args.finalize_to.is_symlink():
            parser.error("Finalization must write to a separate new directory.")
    if args.checkpointed_steps is not None and (args.smoke_validation or args.steps != 42):
        parser.error("Checkpointed mode uses a fixed full epoch and does not validate during fitting.")
    if args.smoke_validation and args.steps > 6:
        parser.error("A full epoch must validate all rows.")
    started = time.monotonic()
    train, valid = read_trainer(args.data)
    checkpoint = check_model(args.model)
    if args.output.is_symlink():
        raise ValueError("Expected a local run directory.")
    if args.finalize_to is None:
        args.output.mkdir(mode=0o700, exist_ok=args.checkpointed_steps is not None)

    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.manual_seed(SEED)
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, trust_remote_code=False)
    base = AutoModelForCausalLM.from_pretrained(
        args.model, local_files_only=True, trust_remote_code=False, use_safetensors=True,
        dtype=torch.bfloat16, attn_implementation="sdpa", device_map={"": "cpu"})
    if base.config.model_type != "qwen2" or base.config.num_hidden_layers != 28 or not (
        1_450_000_000 < base.num_parameters() < 1_600_000_000
    ):
        raise ValueError("Unexpected Qwen 1.5B model shape.")
    base.config.use_cache = False
    load_seconds = time.monotonic() - started
    print(json.dumps({"loaded": True, "secondsIncludingVerification": round(load_seconds, 2),
                      "peakRssMiB": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)}), flush=True)
    adapted = get_peft_model(base, LoraConfig(
        task_type="CAUSAL_LM", r=4, lora_alpha=8, lora_dropout=0,
        target_modules=["q_proj", "v_proj"], layers_to_transform=list(LAYERS)))
    params = {n: p for n, p in adapted.named_parameters() if p.requires_grad}
    if len(params) != 12 or any("lora_" not in n or not any(f".layers.{i}." in n for i in LAYERS) for n in params):
        raise ValueError("Unexpected trainable parameters.")
    initial = {n: p.detach().clone() for n, p in params.items()}
    optimizer = torch.optim.AdamW(params.values(), lr=2e-4)

    def pack(row):
        messages = row["messages"]
        prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=True, add_generation_prompt=True)
        full = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False)
        if full[:len(prompt)] != prompt or not len(prompt) < len(full) <= 512:
            raise ValueError("Cannot safely train truncated or differently formatted input.")
        return torch.tensor([full]), torch.arange(len(prompt)-1, len(full)-1), len(prompt)

    def loss_for(item):
        ids, keep, start = item
        logits = adapted(input_ids=ids, logits_to_keep=keep).logits
        return torch.nn.functional.cross_entropy(logits[0].float(), ids[0, start:])

    def validation():
        adapted.eval()
        with torch.inference_mode():
            losses = [float(loss_for(item)) for item in valid_items]
        if not all(math.isfinite(value) for value in losses):
            raise ValueError("Non-finite validation loss.")
        return sum(losses) / len(losses)

    indices = list(range(len(train)))
    random.Random(SEED).shuffle(indices)
    indices = indices[:args.steps]
    train_items = [pack(train[i]) for i in indices]
    if args.checkpointed_steps is not None or args.finalize_to is not None:
        from resume_qwen15 import restore, save

        checkpoint_root = args.output/"checkpoints"
        if checkpoint_root.is_symlink() or any(p.name != "checkpoints" for p in args.output.iterdir()):
            raise ValueError("Checkpointed mode accepts only its own run directory.")
        checkpoint_root.mkdir(mode=0o700, exist_ok=True)
        binding = {"protocol": "qwen15-e4-adamw-v1", "checkpointSha256": checkpoint, "seed": SEED,
                   "trainSha256": TRAINER_FILES["train.jsonl"][1], "validSha256": TRAINER_FILES["valid.jsonl"][1],
                   "layers": list(LAYERS), "indices": indices, "torch": str(torch.__version__)}
        done = restore(checkpoint_root, binding, params, optimizer)
        if args.finalize_to is None:
            print(json.dumps({"resumedAfter": done, "nextRow": indices[done] if done < len(indices) else None}), flush=True)
            adapted.train()
            for i in range(done, min(len(train_items), done+args.checkpointed_steps)):
                timer = time.monotonic()
                optimizer.zero_grad(set_to_none=True)
                loss = loss_for(train_items[i])
                if not torch.isfinite(loss):
                    raise ValueError("Non-finite training loss.")
                loss.backward()
                optimizer.step()
                save(checkpoint_root, i+1, binding, params, optimizer)
                print(json.dumps({"checkpointedStep": i+1, "rowIndex": indices[i],
                                  "seconds": round(time.monotonic()-timer, 2), "loss": float(loss.detach())}), flush=True)
            # No conventional adapter or result.json: the evaluator cannot accept an unchecked run.
            return
        if done != 42:
            raise ValueError("Complete the epoch before validation.")
    valid_indices = [0, 6, 12] if args.smoke_validation else list(range(len(valid)))
    valid_items = [pack(valid[i]) for i in valid_indices]
    if args.finalize_to is not None:
        start_validation = time.monotonic()
        if args.validation_progress is None:
            with adapted.disable_adapter():
                before = validation()
            after = validation()
        else:
            from resume_qwen15 import validation_pair

            identity = {"protocol": "e4-bf16-loss-v1", "base": checkpoint,
                        "valid": TRAINER_FILES["valid.jsonl"][1], "torch": str(torch.__version__),
                        "state": digest(checkpoint_root/"step-42"/"state.safetensors")}

            def measure(item):
                adapted.eval()
                with torch.inference_mode():
                    with adapted.disable_adapter():
                        x = float(loss_for(item))
                    y = float(loss_for(item))
                return x, y

            pairs = []
            for i, item in enumerate(valid_items):
                pairs.append(validation_pair(args.validation_progress, identity, i, lambda: measure(item)))
                print(json.dumps({"validationRowsReady": i+1}), flush=True)
            before = sum(x for x, _ in pairs) / len(pairs)
            after = sum(y for _, y in pairs) / len(pairs)
        print(json.dumps({"stage": "separate-validation", "seconds": round(time.monotonic()-start_validation, 2)}), flush=True)
    else:
        start_validation = time.monotonic()
        before = validation()
        print(json.dumps({"stage": "validation-before", "seconds": round(time.monotonic()-start_validation, 2)}), flush=True)
        adapted.train()
        for step, item in enumerate(train_items, 1):
            timer = time.monotonic()
            optimizer.zero_grad(set_to_none=True)
            loss = loss_for(item)
            if not torch.isfinite(loss):
                raise ValueError("Non-finite training loss.")
            loss.backward()
            optimizer.step()
            print(json.dumps({"step": step, "seconds": round(time.monotonic()-timer, 2), "loss": float(loss.detach())}), flush=True)
        start_validation = time.monotonic()
        after = validation()
        print(json.dumps({"stage": "validation-after", "seconds": round(time.monotonic()-start_validation, 2)}), flush=True)
    changed = sum(not torch.equal(p, initial[n]) for n, p in params.items())
    if not changed:
        raise ValueError("No adapter tensors changed.")
    print(json.dumps({"stage": "save-adapter", "changedTensors": changed}), flush=True)
    result_root = args.finalize_to or args.output
    if args.finalize_to is not None:
        result_root.mkdir(mode=0o700)
    adapter = result_root / "adapter"
    adapted.save_pretrained(adapter, safe_serialization=True)
    reloaded = PeftModel.from_pretrained(adapted.unload(), adapter, local_files_only=True)
    saved = {n: p for n, p in reloaded.named_parameters() if "lora_" in n}
    if saved.keys() != params.keys() or any(not torch.equal(saved[n], p) for n, p in params.items()):
        raise ValueError("Adapter reload did not match the fitted tensors.")
    result = {
        "modelRevision": MODEL_REVISION, "checkpointSha256": checkpoint, "trainingRevision": "e4",
        "trainSha256": TRAINER_FILES["train.jsonl"][1], "validSha256": TRAINER_FILES["valid.jsonl"][1],
        "seed": SEED, "steps": len(indices), "indices": indices, "trainableLayers": LAYERS,
        "trainableParameters": sum(p.numel() for p in params.values()), "changedTensors": changed,
        "adapterReloadMatches": True, "adapterSha256": digest(adapter / "adapter_model.safetensors"),
        "meanValidationLossBefore": before, "meanValidationLossAfter": after, "validationRows": len(valid_items), "validationIndices": valid_indices,
        "loadSecondsIncludingVerification": round(load_seconds, 2), "seconds": round(time.monotonic()-started, 2),
        "peakRssMiB": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2),
    }
    write_summary(result_root / "result.json", result)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
