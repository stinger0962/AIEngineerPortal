"""Local scoring only; the JSON request has no reference answers or patient data."""
import argparse
import json
import math
from pathlib import Path

from cpu_lora_e2 import digest

PINNED = {
    "model.safetensors": "ced967c45fd1902eb92716c9ceeca7c95a936770ea9db611f5a841b926e33fbd",
    "tokenizer.json": "9eb652ac4e40cc093272bbbe0f55d521cf67570060227109b5cdc20945a4489e",
}
EXPECTED = ["config.json", "special_tokens_map.json", "tokenizer_config.json"]
POOLS = ("fixedLexicalTop4", "allReviewed")
PLAN_SHA = "c80b67a0156e8be65e9ecef2f237f4dd9be0e69320bf2a55a57eaaa51fd3aa56"


def validate_plan(plan):
    if len(plan)!=34 or len({row["id"] for row in plan})!=34:
        raise ValueError("Expected the thirty-four visible E5 requests.")
    for row in plan:
        if set(row)!={"id","query",*POOLS} or len(row["query"])>240:
            raise ValueError("Unexpected rank request.")
        if not (len(row["fixedLexicalTop4"])<=4 and len(row["allReviewed"])==51):
            raise ValueError("Unexpected candidate count.")
        for pool in POOLS:
            if len({x["id"] for x in row[pool]})!=len(row[pool]) or any(
                    set(p)!={"id","text"} or not 1<=len(p["text"])<=200 for p in row[pool]):
                raise ValueError("Only fixed editorial excerpts are allowed.")
        full={p["id"]:p for p in row["allReviewed"]}
        if any(full.get(p["id"])!=p for p in row["fixedLexicalTop4"]):
            raise ValueError("Lexical candidates are not members of the fixed wider corpus.")


def rank(row,score):
    passage_ids=[p["id"] for p in row["allReviewed"]]
    pairs=[(row["query"],p["text"]) for p in row["allReviewed"]]
    scores=score(pairs)
    if len(scores)!=len(pairs) or not all(math.isfinite(x) for x in scores):
        raise ValueError("Invalid rank scores.")
    indexed=dict(zip(passage_ids,scores))
    return {"id":row["id"],**{
        k:sorted((p["id"] for p in row[k]),key=lambda i:(-indexed[i],i)) for k in POOLS
    }}


def preflight(path):
    for name in [*PINNED,*EXPECTED]:
        if not (path/name).is_file() or (path/name).is_symlink():
            raise ValueError(f"Missing regular pinned model asset: {name}")
    for name,sha in PINNED.items():
        if digest(path/name)!=sha:
            raise ValueError(f"Wrong model artifact: {name}")
    config=json.loads((path/"config.json").read_text())
    if config.get("auto_map") or config.get("model_type")!="xlm-roberta":
        raise ValueError("Only built-in XLM-R is allowed.")


def bge_scores(path):
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    torch.set_num_threads(4)
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(path,local_files_only=True,
        trust_remote_code=False,use_safetensors=True).eval()

    def score(pairs):
        values=[]
        with torch.inference_mode():
            for i in range(0,len(pairs),12):
                batch=pairs[i:i+12]
                left,right=zip(*batch)
                inputs=tokenizer(list(left),list(right),padding=True,return_tensors="pt")
                if inputs["input_ids"].size(1)>512:
                    raise ValueError("Do not truncate reviewed inputs.")
                logits=model(**inputs).logits
                if logits.shape!=(len(batch),1):
                    raise ValueError("Expected one relevance logit per pair.")
                values.extend(logits[:,0].tolist())
        return values
    return score


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ["plan","model","out"]:
        cli.add_argument("--"+key,type=Path,required=True)
    args=cli.parse_args()
    preflight(args.model)
    if digest(args.plan)!=PLAN_SHA:
        raise ValueError("Only the exact public editorial E5 request packet is accepted.")
    plan=json.loads(args.plan.read_text())
    validate_plan(plan)
    score=bge_scores(args.model)
    with args.out.open("x",encoding="utf-8") as f:
        json.dump([rank(row,score) for row in plan],f,ensure_ascii=False)
        f.write("\n")
