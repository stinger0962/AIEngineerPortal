#!/bin/sh
set -eu
dest="$1"
curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location --retry 2 --max-time 180 \
  'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q3_k_m.gguf' \
  -o "$dest.tmp"
printf '%s  %s\n' 58cb5c05ecef48e82961f1a2be6544145ea26136f69dddda4bbbd092f0e4b993 "$dest.tmp" | sha256sum -c -
mv "$dest.tmp" "$dest"
