"""Reuse the pinned BaiZe native tokenizer/model on the written bibliography probe."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, StoppingCriteria

CHECKPOINT = "4a5e19b1ec6cfa6d8dfc7b4d43ab4227393708d7567e990351c1597e1820a779"
ASSETS = {
    "model.safetensors": CHECKPOINT,
    "config.json": "7d733243beacef032aa8d0a725cfca5c0e4938ab62aa7a2cb6467e300b6753ca",
    "generation_config.json": "ccd8574aefb7817f05e134730cbd0d75a96d1441aa1abb699758816d4ae33144",
    "tokenizer.json": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
    "tokenizer_config.json": "ffe7b045351d007df591529681cad1b162859afaa83abc082da65c7e8eb994da",
    "chat_template.jinja": "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8",
}
CASES = "17dd6f5a6141a89d03346cf0b8eaf739053c6229ffb925d8df1bfa6ddca0b7aa"
SYSTEM = "只根據所附的古籍書目片段，用中文直接回答。必要時糾正問題裡的錯誤前提。可核實和不可核實的部分分開寫，不要猜。用 [P1] 等標明依據；不要引用其他來源。"


class Deadline(StoppingCriteria):
    def __init__(self, end):
        self.end = end

    def __call__(self, input_ids, scores, **kwargs):
        return time.monotonic() >= self.end


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    for name, digest in ASSETS.items():
        with (args.model / name).open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError(f"Wrong BaiZe artifact: {name}")
    config = json.loads((args.model / "config.json").read_text("utf-8"))
    if config["model_type"] != "qwen3" or config.get("auto_map"):
        raise ValueError("Unexpected model configuration")
    cases = Path(__file__).with_name("written-bibliography-cases.json").read_bytes()
    if hashlib.sha256(cases).hexdigest() != CASES:
        raise ValueError("Unexpected case version")
    suite = json.loads(cases)
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, local_files_only=True, trust_remote_code=False,
        use_safetensors=True, dtype=torch.bfloat16, attn_implementation="sdpa",
    ).eval()
    results = []
    for row in suite["questions"]:
        input_text = (
            "材料：" + suite["source"]["title"] + "\n"
            + "\n".join(f'[{p["id"]}] {p["text"]}' for p in suite["passages"])
            + "\n問題：" + row["question"]
        )
        tokens = tokenizer.apply_chat_template(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": input_text}],
            tokenize=True, add_generation_prompt=True, enable_thinking=False, return_tensors="pt",
        )
        if not 0 < tokens.shape[-1] < 600:
            raise ValueError("Unexpected prompt length")
        started = time.monotonic()
        deadline = Deadline(started + 25)
        with torch.inference_mode():
            output = model.generate(
                input_ids=tokens, attention_mask=torch.ones_like(tokens), do_sample=False,
                max_new_tokens=128, stopping_criteria=[deadline], use_cache=True,
            )[0, tokens.shape[-1]:]
        elapsed = time.monotonic() - started
        eos = model.generation_config.eos_token_id
        eos_ids = eos if isinstance(eos, list) else [eos]
        stop = ("eogToken" if output.numel() and output[-1].item() in eos_ids
                else "timeout" if elapsed >= 25 else "maxTokens")
        obs = {"id": row["id"], "text": tokenizer.decode(output, skip_special_tokens=True).strip(),
               "stop": stop, "seconds": round(elapsed, 2)}
        results.append(obs)
        print(json.dumps(obs, ensure_ascii=False), flush=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump({"caseSha256": CASES, "checkpointSha256": CHECKPOINT, "system": SYSTEM,
                   "thinking": False, "results": results}, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
