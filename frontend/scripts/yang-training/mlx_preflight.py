"""Inspection only: never installs, downloads, or trains."""
import argparse
import hashlib
import importlib.metadata
import json
import platform
import shutil
import subprocess
from pathlib import Path

MODEL = {
    "repository": "mlx-community/Qwen3-4B-Instruct-2507-4bit",
    "revision": "50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b",
    "file": "model.safetensors",
    "bytes": 2263022417,
    "sha256": "2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f",
}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def dataset_manifest(data):
    result = {}
    for part in ("train", "valid"):
        path = data / f"{part}.jsonl"
        assert path.stat().st_size <= 1_000_000, "Expected a small local pilot JSONL."
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
        assert rows, f"Empty pilot split: {part}"
        for row in rows:
            assert set(row) == {"messages"}
            assert [m["role"] for m in row["messages"]] == ["system", "user", "assistant"]
            assert all(isinstance(m["content"], str) and m["content"].strip() for m in row["messages"])
        result[part] = {"rows": len(rows), "sha256": digest(path)}
    return result


def weights_verified(root):
    if root is None:
        return False
    path = root / MODEL["file"]
    if not path.is_file() or path.stat().st_size != MODEL["bytes"] or digest(path) != MODEL["sha256"]:
        return False
    try:
        config = json.loads((root / "config.json").read_text(encoding="utf-8"))
        return (config.get("model_type") == "qwen3"
                and (config.get("quantization") or {}).get("bits") == 4
                and all((root / key).is_file() for key in ("tokenizer.json", "tokenizer_config.json")))
    except (OSError, ValueError, AttributeError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Directory from data.mjs --expanded")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--adapter", type=Path)
    args = parser.parse_args()
    system, arch = platform.system(), platform.machine()
    compatible = system == "Darwin" and arch == "arm64"
    mem_bytes = None
    if compatible:
        mem_bytes = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"], text=True).strip())
    try:
        version = importlib.metadata.version("mlx-lm")
    except importlib.metadata.PackageNotFoundError:
        version = None
    cli = shutil.which("mlx_lm.lora")
    files_ok = weights_verified(args.model)
    data = dataset_manifest(args.data)
    pilot_ok = data["train"]["rows"] >= 15 and data["valid"]["rows"] >= 6
    unused_output = args.adapter is not None and not args.adapter.exists()
    recommended_memory = bool(mem_bytes and mem_bytes >= 16 * 1024**3)
    failures = []
    if not compatible:
        failures.append("not-apple-silicon")
    elif not recommended_memory:
        failures.append("below-16GiB-pilot-floor")
    if not (cli and version):
        failures.append("mlx-lm-training-cli-unavailable")
    if not files_ok:
        failures.append("pinned-local-4bit-weights-unverified")
    if not pilot_ok:
        failures.append("expanded-pilot-missing")
    if not unused_output:
        failures.append("choose-new-adapter-directory")
    report = {"status":"not-ready" if failures else "preflight-passed", "host":{"system":system,"arch":arch,"memoryBytes":mem_bytes},
              "mlxLmVersion":version,"model":MODEL,"weightsVerified":files_ok,"data":data,"reasons":failures,
              "notice":"Readiness only, no training or guarantee the model fits."}
    if not failures:
        report["commandEnvironment"] = {"HF_HUB_OFFLINE":"1", "TRANSFORMERS_OFFLINE":"1", "HF_HUB_DISABLE_TELEMETRY":"1"}
        report["command"] = [
            cli, "--train", "--model", str(args.model.resolve()), "--data", str(args.data.resolve()),
            "--adapter-path", str(args.adapter.resolve()), "--iters", "20", "--batch-size", "1",
            "--num-layers", "4", "--max-seq-length", "768", "--learning-rate", "0.0001",
            "--grad-checkpoint", "--mask-prompt",
        ]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
