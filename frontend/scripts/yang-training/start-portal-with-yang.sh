#!/bin/sh
set -eu
# The worker is loopback-only and never participates in the main Portal health
# endpoint. Not respawning it repeatedly also avoids a memory-pressure loop.
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON /app/scripts/yang-training/serve-yang-session-local.mjs /app/yang-runtime/model.gguf &
worker=$!
node /app/node_modules/next/dist/bin/next start -p 3000 &
web=$!
trap 'kill "$web" "$worker" 2>/dev/null || true' INT TERM EXIT
wait "$web"
