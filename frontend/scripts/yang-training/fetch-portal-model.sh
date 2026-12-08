#!/bin/sh
set -eu
dest="$1"
curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location --retry 2 --max-time 180 \
  'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf' \
  -o "$dest.tmp"
printf '%s  %s\n' 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e "$dest.tmp" | sha256sum -c -
mv "$dest.tmp" "$dest"
