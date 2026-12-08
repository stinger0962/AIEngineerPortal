#!/bin/sh
set -eu
# The worker is loopback-only and never participates in the main Portal health
# endpoint. Not respawning it repeatedly also avoids a memory-pressure loop.
limit=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || true)
case "$limit" in
  ''|max|*[!0-9]*) echo 'Yang worker disabled: no bounded container memory.'; worker="" ;;
  *) if [ "$limit" -le 1610612736 ] && [ "$limit" -gt 0 ]; then
       node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON /app/scripts/yang-training/serve-yang-session-local.mjs /app/yang-runtime/model.gguf &
       worker=$!
     else
       echo 'Yang worker disabled: container memory must be capped at 1536 MiB.'
       worker=""
     fi ;;
esac
node /app/node_modules/next/dist/bin/next start -p 3000 &
web=$!
trap 'kill "$web" 2>/dev/null || true; if [ -n "$worker" ]; then kill "$worker" 2>/dev/null || true; fi' INT TERM EXIT
wait "$web"
