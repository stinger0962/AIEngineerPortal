# Local conversational preview

On a localhost-only development server, set `YANG_SESSION_PREVIEW=1`; open
`/toolkits/yang` and choose the prominent dialogue entry. Start the offline
gateway with `YANG_LLAMA_MODULE` set to the absolute path to node-llama-cpp
3.22.4's `dist/index.js`, then run
`node scripts/yang-training/serve-yang-session-local.mjs /absolute/model.gguf`.
The gateway verifies the pinned Qwen 1.5B Q4 file and only listens on loopback.
Use invented examples only. The real model reads the proposed question and
interprets a narrow conversational objective; the response uses reviewed
advice and links, not unchecked generated medical text. Scope is separately
confirmed; this is not a validated triage tool.

The user can explicitly save a topic and one reviewed trial-outcome enum,
continue after reopening and delete that memory. Full turns are only in
the current page and are not written to storage or logs. No identity, health
record store, provider or production deployment is enabled by this code.

Start the development instance with the flag, then run
`node scripts/yang-session-browser-smoke.mjs http://127.0.0.1:PORT` using the
existing local Playwright/Chromium environment variables. No mock gateway:
the smoke needs the real offline model and checks novel plain-text prompts,
source-scoped advice, repeat advice changing with memory, delete, unsupported
use, no outside browser traffic and 320 px width.

## Offline natural-prose check (not wired into the app)

`eval-session-drafts.mjs` gives Qwen the reviewed passages and the user's
synthetic question, including one explicitly saved observation. It asks for
new prose, not a label; no scoring keys are included. Each item gets a new
native context. Six of six completed (1.94–2.30 s); two met the manual
acceptance criteria (relevant, supported, respects conditions and memory).
The model repeated a previously unsuccessful action, omitted the
no-driving guidance, and offered a chewing option to a case that had ruled
out safe chewing. It also failed to directly address a false attribution.
The linked hashes in `session-draft-editorial-review.json` identify what was
reviewed without including raw responses. This small visible set is not a
blind, clinical, or deployment-ready evaluation. Keep model-written prose
off the screen; the app preserves the authoritative precautions and confirmed
memory separately.

The local conversation now resolves a clarification within the same turn:
the question is not repeated as a second message, and an explicit change of
topic does not require typing it again. A known combination of drowsiness and
driving terms takes the [reviewed NHTSA driving-safety route](https://www.nhtsa.gov/risky-driving/drowsy-driving)
before inference; no food suggestion is shown in that branch. Clearly stating
an inability to chew prevents the gum suggestion. These are narrow controls
for recognized examples, not comprehensive symptom detection or risk triage.
