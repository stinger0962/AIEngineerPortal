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
