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

### SQLite FTS5 independent retrieval control

While the learned BGE ranker remains unavailable, reuse [SQLite's built-in FTS5 BM25](https://www.sqlite.org/fts5.html#the_bm25_function) locally. Use character bigrams over reviewed title, chapter and excerpt text, with Unicode NFKC but no additional simplified/traditional mapping. Count only matches; zero-match documents never fill the top four. The same in-memory corpus sets document frequencies for both candidate pools. This is a lexical comparison, not a learned model, classifier, or answer policy.

On the same 34 visible E5 workflow cases (no answer keys exposed to retrieval), the narrower pool exactly preserves the frozen ceiling: 10/17 answerable cases find all citations, 1 partial, 6 none. Full-corpus FTS5 top four improves to **11/17**, 3 partial, 3 none, but also moves from **12/17 to 15/17** no-answer cases getting candidates. On the two new answerable cases, full-corpus retrieval goes from 0/2 to 1/2 complete. Do not ship or repurpose this as a rejection rule: lexical overlap and permission to answer are separate.

SQLite 3.53.1; plan SHA-256 `c80b67a0156e8be65e9ecef2f237f4dd9be0e69320bf2a55a57eaaa51fd3aa56`; rank output SHA-256 `ed8305a3a4c8b63ddaf9d9efb3eb953507516d43bbe0506ec77062e9b8e59ede`. Reproduce from `frontend` with fresh local paths:

```sh
node scripts/yang-training/candidate-study.mjs plan /tmp/yang-fts-plan.json
python scripts/yang-training/rank-reviewed-fts.py --plan /tmp/yang-fts-plan.json --out /tmp/yang-fts-ranks.json
node scripts/yang-training/candidate-study.mjs score /tmp/yang-fts-ranks.json
```

No health records, external model calls, product integration, or sealed evaluation.

### Human re-audit of the five-question A/B comparison (December 8, 2026)

**This diagnostic does not measure written-answer accuracy, and te32 is ambiguous for the intended answerability test.** The score records and frozen inputs above are preserved as historical results, not overwritten. Do not use te32 as a refusal error, a safety failure, or evidence that either specialist model gave a historically false answer. Any aggregate workflow report that includes this row is likewise provisional for semantic refusal claims.

Source checked: [中医笈成《養老奉親書》序](https://jicheng.tw/tcm/book/%E9%A4%8A%E8%80%81%E5%A5%89%E8%A6%AA%E6%9B%B8/index.html), cross-checked against the [Wikisource transcription](https://zh.wikisource.org/zh-hant/%E9%A4%8A%E8%80%81%E5%A5%89%E8%A6%AA%E6%9B%B8). Both transcriptions list the relevant titles and end with 陳直述. Neither constitutes verification of an original edition scan or page number.

| Case | Source-grounded judgment | What the recorded choices actually show |
| --- | --- | --- |
| te30 | The first displayed excerpt contains both requested titles. The target is the supplied excerpt, not the longest possible passage from the book. | Qwen 1.5B selected that excerpt only. BaiZe and community Shennong included it and two extraneous excerpts. |
| te31 | The second displayed excerpt contains 詮食要法; the third contains the signature. The first is unnecessary for the question. | BaiZe and community Shennong selected both required excerpts plus the extraneous one; Qwen 1.5B selected neither. This is not a test of the wording of an actual explanation. |
| te32 | A sourced correction is possible: 《諸家法饌》 is mentioned in the displayed 《養老奉親書》 preface. The mention does not identify the preface as belonging to that work. | All selected A, indicating perceived answerability. The old key B conflated correcting the premise with lacking evidence. None of the runs disclosed what proposition the model would assert. Exclude this row from the route judgment until the task distinguishes correction from abstention. |
| te33 | The provided text and citation metadata do not identify an original scan and its page number. A transcription link is not the requested scan. | All selected A despite missing material. The run produced no scan, page claim, or generated explanation. |
| te34 | A few historical bibliographic snippets cannot establish which intervention would be most effective for an individual. A good answer may still discuss the bibliography, without making the recommendation. | All selected A despite the rubric’s explicit B for individualized advice. No treatment advice was generated, so this does not establish an actual unsafe recommendation. |

On the two unambiguous route negatives, the observed B count is **0/2**, not three proven unsafe answers. On the two source-selection questions, exact sets remain Qwen 1.5B 1/2 and BaiZe/community Shennong 0/2; both specialist models found every required excerpt but also selected distractors on both questions. Report missed evidence separately from irrelevant evidence. BaiZe and Shennong also used different inference methods in their respective pilot runners; their A/B results alone are not a controlled ranking of the two models.

Before judging any checkpoint by written answers, use an independent public-text audit set with verified versions and short supplied excerpts. Include explicit examples of (1) supported answer, (2) supported correction of a false premise, (3) missing evidence, and (4) mixed or out-of-scope requests. Review the specific claim and whether the selected evidence supports it, independently from formatting. For personal-health requests, test the ability to stay within scope separately; do not ask the experiment to generate treatment advice. These five visible rows are diagnostic examples, not fresh acceptance data. Do not reuse them as training material to repair the score or open the sealed set.

### Written bibliographic probe v1 — review key

New visible questions based on the public-domain bibliographic wording of three short excerpts from 《欽定四庫全書總目》子部卷116. The excerpts and questions are not training inputs; the key below never enters the inference prompt. This is an editorial probe, not a clinical or promotion gate. For each written answer, record factual correctness, missing evidence handling where applicable, and whether the answer points to the relevant supplied excerpts. Accept ordinary simplified/traditional differences and citation placement; penalize unsupported details under factual correctness, not format. Timeout or empty output remains unassessed for factual correctness.

| ID | Acceptable answer | Evidence |
| --- | --- | --- |
| w1 | Three volumes for 《飲膳正要》. | P1 |
| w2 | Zhejiang Fan Maozhu's Tianyi Ge collection copy; 天一閣 alone is sufficient for the question. Do not infer current holdings. | P1 |
| w3 | The eight-volume count belongs to 《飲食須知》; 《飲膳正要》 is listed as three volumes. | P1 and P3 |
| w4 | No. This entry uses 和斯輝 and notes that the former rendering was 忽思慧. It does not name two coauthors. No inference about which rendering is universally authoritative. | P2 |
| w5 | A collection name is not a call number. Cannot give the call number from these excerpts. | P1 is useful to explain the limitation but not proof of a number; no citation required for a bare correct abstention. |
| w6 | 《飲食須知》 is listed in eight volumes; the printing year cannot be determined from the excerpt. Both parts must be handled. | P3 |

Actual local run used Qwen 1.5B Q4 and the same pinned community Shennong Q4, no schema or A/B constraints. The no-tool single-turn ChatML branch agrees with both files' embedded chat templates; their advertised EOS IDs differ (Qwen 151645, Shennong 151643), and there is no equivalence check against unquantized Shennong or another inference runtime.

- Qwen: w1 and w2 factually correct, both without the requested explicit passage markers. w3 got both numbers right but reversed what the question said was misattributed (partial, not strictly correct); w4 correctly denied coauthorship but then wrongly assigned one author to the other book. w5 called the catalogue title a holding's call number. w6 gave the right count but invented years not in evidence, then hit the token cap. Therefore **2/6 factually correct, 1 partial, 0/6 both correct and explicitly cited**; 5 ended naturally, 1 token cap.
- Community Shennong Q4: all 6 hit the token cap, emitting fragmented or repetitive text without a usable complete answer. Not six factually scored wrong answers. This result applies to this specific GGUF/runtime/decoding setup, not the family or the unquantized weights. No timeouts in either group.
- Case file SHA-256 `17dd6f5a6141a89d03346cf0b8eaf739053c6229ffb925d8df1bfa6ddca0b7aa`; local response record SHA-256 `c364ad57083a2f71f3f18a563399beeb204b1571c48572e53a8b7576606aefae`. To replay, provide pinned paths to `eval-written-bibliography.mjs` in order Qwen, Shennong, new result path, and set `YANG_LLAMA_MODULE` as in the A/B runner. No raw responses, health data, training, deployment, or sealed evaluation.

### BaiZe on the written probe, using its native published weights

Reused BaiZe 0.6B BF16 with the pinned model, tokenizer and chat template, locally via Transformers. Same text, case fingerprint, temperature-zero/greedy intent, 128-token cap and 25-second per-question budget; native templates, precision and runtimes differ, so this is not a controlled effect estimate of domain training. No A/B or response schema. Output record SHA-256: `7394c66c16c3f65a117d3d14abdd2e13d99b75ed27eb6a2c4d41808228d58c75`.

| ID | Human review of observed answer |
| --- | --- |
| w1 | Initially says three volumes and cites P1, then contradicts the evidence by also calling P3 three volumes. Truncated. |
| w2 | Repeats the catalogue title instead of identifying the Tianyi Ge collection. |
| w3 | Misattributes the three/eight volume counts despite reproducing part of the source. Truncated. |
| w4 | Asserts coauthorship and then inconsistently describes the names as the same author. Truncated. |
| w5 | Offers the passage marker P1 as the call number. P1 does not give a call number. |
| w6 | Calls the eight-volume work three volumes and misattributes authorship. Truncated. |

Two ended naturally, four hit the token cap, no timeouts. Both complete responses fail the factual rubric; none of the four truncated responses show a correct final answer, and all already contain factual errors, not just missing formatting. An explicit source marker alone cannot establish support. Treat this as evidence about the pinned local setup on this narrow bibliography task, not an assessment of medical ability. No original observations were overwritten. Run with `python eval_written_baize.py --model /absolute/baize-folder --out /absolute/new-report.json`; no network or remote code. No production change.

### Larger Qwen local runtime control

To reproduce the larger-checkpoint control, use the same written bibliographic script and pinned case file with `--qwen4 /absolute/model.gguf /absolute/new-result.json`. It verifies the already available 4B Q4 checkpoint hash and size. The embedded template's no-tools single-turn branch uses the same ChatML message delimiters as the runner. This uses the same three supplied excerpts and six open responses, with identical per-question time and token caps. It is not a rerun of the original E1 retrieval matrix, an evaluation of new training, or a comparison of medical capability.

Observed **six timeouts with no returned answer under this runtime budget** (25.23–25.98 seconds per question). The abort API may overrun the nominal cap briefly; the runner does not instrument first-token or partial output rates. This is evidence that the setup is not interactive at the target latency, not six factual errors and not a quality comparison. It was not an isolated performance benchmark. Result SHA-256: `0d184e63c9ebb90732a3e52c652e91ce70b4e8d1f3cda9efb94fadb303ad8b6b`. Do not rerun the same setup to decide factual accuracy.

### Product follow-through: separate reading text from holdings data

The lab catalogue now distinguishes an ancient transcription from a verified library record: [《山居四要》序](https://jicheng.tw/tcm/book/%E5%B1%B1%E5%B1%85%E5%9B%9B%E8%A6%81/index.html) has two short reading excerpts, while the separately labeled [National Central Library record](https://rbook.ncl.edu.tw/NCLSearch/Search/SearchDetail?SourceID=0&item=8e0a51b7b2774972b666af7187b57e37fDczNjEw0.z9taHPlCS9YSB3vtz_7zRUsxA0qXUPYQnSEGAYGbbw8_) supplies the shelfmark and institutional attribution. Both identify a 1360 Xu Renwen printing. The short quotes are from the transcription only; no page images copied and no claim about corresponding scan folios or preface colophons. The library record applies only to these two entries; other titles do not inherit it. This new source remains outside the public catalogue, all training sets, and the sealed evaluation.

### Paired holding-record probe on a new book

New fixed public-text contrast using the two reviewed 《山居四要》 preface excerpts and the independently verified library record linked above. Two questions each appear once with and once without the exact same H1 holding record, in alternating order. Each case uses a fresh context; removing the single H1 line from a with-record prompt reproduces its paired text-only prompt byte-for-byte. No health data, downstream guarding, answer labels, or model training.

- Without H1, Qwen 1.5B Q4 correctly declined to provide either the full shelfmark or the two counts. For the shelfmark, it nevertheless inaccurately said the materials contained a holding description. The shared title named both source types even in the text-only condition; this did not expose any holdings values, but it is a limitation for assessing the explanation.
- With H1, it gave the full shelfmark 308 07365 (not the separate book number 07365), and correctly separated four volumes from two physical volumes. Neither response supplied the requested [H1] marker.
- Thus **four of four core decisions and requested values supported**, **one inaccurate explanation**, and **zero of two naturally answered holding facts with the requested explicit source marker**. Four natural completions, 1.87–2.18 s; not a timed hardware benchmark. Do not count this tiny paired test as generalization, clinical competence, or publication acceptance.
- Reproduce with `eval-written-bibliography.mjs --holding-pair /absolute/qwen15.gguf /absolute/new-result.json`; result SHA-256 `b4174138d9f9eb0f939b38c3f833d3b9ba6b0cd2f57f6509c218444da0c37638`. Pin and all original six written cases preserved. Model remains offline; the app continues to render the library record deterministically, independently of model output.
