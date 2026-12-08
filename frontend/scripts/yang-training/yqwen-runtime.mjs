import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createReadStream} from "node:fs";

export const qwenSpec={
  repository:"Qwen/Qwen2.5-1.5B-Instruct-GGUF",
  revision:"91cad51170dc346986eccefdc2dd33a9da36ead9",
  file:"qwen2.5-1.5b-instruct-q4_k_m.gguf",bytes:1117320736,
  sha256:"6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
};
export const tinySpec={
  repository:"Qwen/Qwen2.5-0.5B-Instruct-GGUF",
  revision:"9217f5db79a29953eb74d5343926648285ec7e67",
  file:"qwen2.5-0.5b-instruct-q4_k_m.gguf",bytes:491400032,
  sha256:"74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
};
export async function verifyModel(path,spec=qwenSpec){
  const h=createHash("sha256");
  let size=0;
  for await(const chunk of createReadStream(path)){size+=chunk.length;h.update(chunk);}
  assert.equal(size,spec.bytes);
  assert.equal(h.digest("hex"),spec.sha256);
}
