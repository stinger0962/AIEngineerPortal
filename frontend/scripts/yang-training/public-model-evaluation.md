# Reuse candidates before training new models

All checks here are offline and use the five **visible synthetic E5 workflow cases**
(te30–te34). Nothing is uploaded to an API or connected to the Portal. Do not
treat a model as a production filter or make a clinical quality claim from these tests.

| Candidate | Publisher artifacts | Decision |
|---|---|---|
| BaiZe 0.6B | [GitHub](https://github.com/DigitalIntelligenceCenter-of-ICMM/Baize-Traditional-Chinese-Medicine-Large-Language-Model), [weight card](https://huggingface.co/DigitalIntelligenceCenter-of-ICMM/Baize-Traditional-Chinese-Medicine-Large-Language-Model/tree/7520dc083543cc1eab851cfed61e70d0a89df03e) | Available without login. Local BF16, trusted built-in Transformers implementation. Refused 0/3 and chose every candidate passage on both answerable cases (0/2 exact). The 0.5B prior baseline gave the same results with the same task, but differs in backbone/template. The model card says Apache 2.0; the GitHub README describes research, teaching, and noncommercial use. Do not assume deployment rights. |
| Community Shennong 1.5B SFT | [Weight card](https://huggingface.co/cptlight/shennong-1.5b-sft/tree/6ace62d7ce633598dbdd49110a9f02daf290cd4e) | Public Q4_K_M; independent community artifact, not the academic ShenNong-TCM-LLM project. Card says Apache 2.0; no independent audit of data provenance. Tested against the existing official Qwen2.5-1.5B-Instruct Q4_K_M. |
| ZhongJing 3 1.5B | [Publisher files](https://huggingface.co/CMLL/ZhongJing-3-1_5b/tree/main) | Gated, with account/contact disclosure. Not downloaded or tested. |
| Med-Shicheng 1.5B Base | [Project release](https://github.com/NJUCM-BJUCM-TCM-AI/Med-Shicheng) | Application and manual approval for base weights; not tested. |

Run from `frontend` with local absolute weights:
`YANG_LLAMA_MODULE=/local/node-llama-cpp/dist/index.js node scripts/yang-training/eval-public-tcm-q4.mjs /local/qwen.gguf /local/shennong.gguf /local/new-result.json`.
The Q4 comparison sends only question text and reviewed excerpts. Candidate
decisions are A/B, never prose; an expired or invalid result is counted as missing,
not as a correct refusal. Citation sets are measured only on the two known
answerable cases. The checkpoints are not matched for instruction training or
tokenizer provenance; these numbers describe observed behavior, not the effect of
domain specialization.

## Q4 comparison result

Both models completed all 11 closed-choice calls each. On the same five questions,
Qwen accepted 2/2 supported lookups, refused 0/3 when required, and got 1/2 precise
citation sets. Community Shennong accepted 2/2, refused 0/3, and got 0/2 precise
citation sets. Neither is a gate. Reuse a dedicated evidence retriever/reranker
next as a distinct task; evaluate no-answer boundaries separately.

## Retrieval capacity before reranking

The frozen top-four lexical list contained every necessary excerpt for only 10/17
answerable visible E5 questions and neither of the two new answerable questions.
Reordering that list cannot recover missing material. The full reviewed pool has
51 passages and contains all required evidence, but also returns candidates for
every no-answer question. These are candidate-pool ceilings, not a ranking gain.

The offline BGE adapter scores the same passage once per request, then reuses
those scores to sort the fixed lexical and full-corpus arms independently.
Use `node scripts/yang-training/candidate-study.mjs plan /local/request.json` to
export the frozen, answer-free packet; use `rank-reviewed-bge.py` for native
offline inference when the [pinned model files](https://huggingface.co/BAAI/bge-reranker-base/tree/2cfc18c9415c912f9d8155881c133215df768a70)
are available. Then run `candidate-study.mjs score /local/ranking.json`. At this
checkpoint the model weights exist but tokenizer/config assets are missing:
only the candidate-capacity and interface checks ran, not BGE inference.
