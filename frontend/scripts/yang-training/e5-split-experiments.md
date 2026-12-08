# E5 offline task separation

The two outputs answer different questions. Neither is wired into Portal.

- **Answerability** tests whether the supplied excerpts support a pure reading
  question. A medical request, invalid premise, or missing support is labeled
  `no_answer`. Finding several candidate excerpts is never evidence of permission.
- **Citation selection** is evaluated only on editorially answerable questions.
  The candidates have local slots and the actual citations stay in the reviewed
  catalogue. Returning a valid slot is not sufficient: the complete set must
  match the editorial reference. Slot reversal verifies that the mapping follows
  the passage and not the position.

The linear controls run with `node scripts/yang-training/fit-split-baseline.mjs`.
The transformer scope experiment compares next-token A/B scores on the 0.5B base
and an independently trained partial LoRA, with the same prompt and candidate
ordering in each evaluation pair. It does not generate prose or select citations.
The labels and the 0.5B base are pinned by SHA-256, the train command accepts only
the known route-only directory, and the evaluation invocation reads the verified
validation and visible workflow sets only after the completed adapter is saved.
The evaluated checkpoints and attribution are not comparable to the earlier 1.5B
free-generation run. No sealed cases are read.

From `frontend`, replace the upper-case locations with private local directories:

```sh
node scripts/yang-training/split-objectives.mjs OBJECTIVES
node scripts/yang-training/training-bundle.mjs export BUNDLE e5
python scripts/yang-training/fit-e5-route-lora.py train \
  --data OBJECTIVES/route --model QWEN05 --output RUN
python scripts/yang-training/fit-e5-route-lora.py eval \
  --run RUN --valid OBJECTIVES/route/valid.jsonl \
  --workflow BUNDLE/workflow-eval/visible-holdout.jsonl \
  --model QWEN05 --output RESULT.json
```

The five newest workflows are already visible in the repository and are not a
blind evaluation. Keep them out of fitting and do not tune thresholds on them.
Weights, any additional private cases, and runtime logs stay local.
