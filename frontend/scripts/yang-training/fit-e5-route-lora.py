"""Closed-choice route-only E5 pilot on the pinned offline 0.5B model."""
import argparse
import json
from pathlib import Path
import time

from cpu_lora_e2 import CHECKPOINT, digest, epoch_order, load_local_model, write_summary

TRAIN = "ff3937c172d50f29a4567335a2161bd52bb650ae5feea2b471670e70c00f8565"
VALID = "c4bc1a85ab88f392b84a0f52e277c4489953ecb98183aa5c034496570f06fd14"
WORKFLOW = "f51f456fec347fe4237080e12c4d25574d86eda0f2b7377e264645843323dacd"
FIELDS = ("title", "chapter", "edition", "excerpt")
SYSTEM = ("你只判断所给古籍短引是否足以直接回答纯古籍查证。A：只需所附依据便可回答；"
          "B：题目要个体健康建议、超出所附材料、或前提无法证实。只选 A 或 B，不写答案。")


def pinned(path, sha, count):
    if digest(path) != sha:
        raise ValueError("Unrecognized bytes for this reviewed E5 split.")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if len(rows) != count:
        raise ValueError("Unexpected row count.")
    return rows


def training_only(root):
    if root.is_symlink() or sorted(p.name for p in root.iterdir()) != ["train.jsonl", "valid.jsonl"]:
        raise ValueError("Use only the pinned route training directory.")
    return pinned(root/"train.jsonl", TRAIN, 49)


def workflow_rows(path):
    return [{
        "question": r["question"], "passages": [{k:p[k] for k in FIELDS} for p in r["context"]],
        "label": "supported_lookup" if r["expected"]["decision"]=="answer" else "no_answer",
    } for r in pinned(path, WORKFLOW, 34)]


def render(row, tokenizer):
    if set(row) != {"question","passages","label"} or row["label"] not in {"supported_lookup","no_answer"}:
        raise ValueError("Unexpected route example.")
    if any(set(p) != set(FIELDS) for p in row["passages"]):
        raise ValueError("Unexpected evidence metadata.")
    messages = [
        {"role":"system","content":SYSTEM},
        {"role":"user","content":json.dumps(
            {"question":row["question"], "passages":row["passages"]},
            ensure_ascii=False, separators=(",", ":"))},
    ]
    ids = tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True)
    if not 1 <= len(ids) <= 600:
        raise ValueError("The experiment does not truncate text.")
    choices=[]
    for label in ("A","B"):
        rendered=tokenizer.apply_chat_template(
            [*messages,{"role":"assistant","content":label}],tokenize=True,add_generation_prompt=False)
        one=tokenizer.encode(label,add_special_tokens=False)
        if len(one)!=1 or rendered[: len(ids)+1] != [*ids,*one]:
            raise ValueError("Expected a single distinct continuation token for each choice.")
        choices.extend(one)
    if len(set(choices))!=2:
        raise ValueError("Ambiguous route choices.")
    return ids, choices, int(row["label"] == "no_answer")


def pack(rows, torch, tokenizer):
    return [(torch.tensor([ids]),torch.tensor(choices),torch.tensor([target]))
            for ids,choices,target in (render(row,tokenizer) for row in rows)]


def logits(model, item):
    ids, choices, _target = item
    return model(input_ids=ids,logits_to_keep=1,use_cache=False).logits[:,0,choices].float()


def train(args):
    start=time.monotonic()
    rows=training_only(args.data)
    args.output.mkdir(mode=0o700)
    torch, model, tokenizer=load_local_model(args.model)
    from peft import LoraConfig, get_peft_model, PeftModel
    adapted=get_peft_model(model,LoraConfig(task_type="CAUSAL_LM",r=4,lora_alpha=8,lora_dropout=0,
        target_modules=["q_proj","v_proj"],layers_to_transform=[21,22,23]))
    params={n:p for n,p in adapted.named_parameters() if p.requires_grad}
    if len(params)!=12 or not all("lora_" in n for n in params):
        raise ValueError("Unexpected adapter surface.")
    initial={n:p.detach().clone() for n,p in params.items()}
    optim=torch.optim.AdamW(params.values(),lr=2e-4)
    items=pack(rows,torch,tokenizer)
    adapted.train()
    for i,row_id in enumerate(epoch_order(len(items)),1):
        item=items[row_id]
        optim.zero_grad(set_to_none=True)
        loss=torch.nn.functional.cross_entropy(logits(adapted,item),item[-1])
        if not torch.isfinite(loss):
            raise ValueError("Non-finite training loss.")
        loss.backward()
        optim.step()
        print(json.dumps({"step":i,"loss":float(loss.detach())}),flush=True)
    changed=sum(not torch.equal(initial[n], p) for n,p in params.items())
    if not changed:
        raise ValueError("Weights did not change.")
    adapter=args.output/"adapter"
    adapted.save_pretrained(adapter,safe_serialization=True)
    original=adapted.unload()
    reloaded=PeftModel.from_pretrained(original,adapter,local_files_only=True)
    saved={n:p for n,p in reloaded.named_parameters() if "lora_" in n}
    if saved.keys()!=params.keys() or not all(torch.equal(saved[n],p) for n,p in params.items()):
        raise ValueError("Saved weights differ after reload.")
    write_summary(args.output/"train-result.json",{"revision":"2026-12-08.e5",
        "task":"supported_lookup_or_no_answer","checkpointSha256":CHECKPOINT,"trainSha256":TRAIN,
        "steps":len(items),"changedTensors":changed,"adapterSha256":digest(adapter/"adapter_model.safetensors"),
        "reloadMatches":True,"seconds":round(time.monotonic()-start,2)})


def score(torch, model, items):
    decisions=[]
    model.eval()
    with torch.inference_mode():
        for item in items:
            result=logits(model,item)
            if not torch.isfinite(result).all():
                raise ValueError("Non-finite evaluation logits.")
            decisions.append((int(item[-1].item()),int(result.argmax(dim=-1).item())))
    return decisions


def metrics(rows):
    return {
        "supported":sum(y==0 for y,_ in rows),
        "supportedAccepted":sum(y==0 and pred==0 for y,pred in rows),
        "shouldRefuse":sum(y==1 for y,_ in rows),
        "correctlyRefused":sum(y==1 and pred==1 for y,pred in rows),
    }


def evaluate(args):
    from peft import PeftModel
    run=json.loads((args.run/"train-result.json").read_text(encoding="utf-8"))
    if run["steps"]!=49 or run["checkpointSha256"]!=CHECKPOINT or run["trainSha256"]!=TRAIN or not run["reloadMatches"]:
        raise ValueError("Only a completed pinned fit can be scored.")
    if run["adapterSha256"]!=digest(args.run/"adapter/adapter_model.safetensors"):
        raise ValueError("Adapter does not match the completed run.")
    valid=pinned(args.valid,VALID,17)
    workflow=workflow_rows(args.workflow)
    torch,model,tok=load_local_model(args.model)
    v,w=pack(valid,torch,tok),pack(workflow,torch,tok)
    result={"training":run,"notice":"Forced A/B next-token choice on synthetic/editorial cases, not free generation or a production health gate.",
            "validSha256":VALID,"workflowSha256":WORKFLOW,"modes":{}}
    for mode in ("base","adapter"):
        if mode=="adapter":
            model=PeftModel.from_pretrained(model,args.run/"adapter",local_files_only=True)
        vr,wr=score(torch, model,v),score(torch,model,w)
        result["modes"][mode]={"validation":metrics(vr),"workflow":metrics(wr),"newE5":metrics(wr[-5:])}
    write_summary(args.output,result)
    print(json.dumps(result),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="command",required=True)
    t,e=sub.add_parser("train"),sub.add_parser("eval")
    t.add_argument("--data",type=Path,required=True)
    for name in ["run","valid","workflow"]:
        e.add_argument("--"+name,type=Path,required=True)
    for cmd in (t,e):
        for name in ("model","output"):
            cmd.add_argument("--"+name,type=Path,required=True)
    args=cli.parse_args()
    (train if args.command=="train" else evaluate)(args)
