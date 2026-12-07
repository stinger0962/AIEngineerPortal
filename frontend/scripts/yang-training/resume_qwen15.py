"""Local, checksummed safetensors checkpoints for a fixed AdamW run."""
import json
import math
import os
from pathlib import Path
import re
import tempfile

from cpu_lora_e2 import digest, write_summary

STATE = ("step", "exp_avg", "exp_avg_sq")
NAME = re.compile(r"^step-(\d{2})$")


def latest(root, limit=42):
    found = []
    for entry in root.iterdir():
        name = NAME.fullmatch(entry.name)
        if entry.name.startswith(".pending-"):
            continue  # A process was interrupted before publishing.
        if not name or entry.is_symlink() or not entry.is_dir() or not 1 <= int(name[1]) <= limit:
            raise ValueError(f"Unexpected checkpoint entry: {entry.name}")
        found.append((int(name[1]), entry))
    found.sort()
    if [i for i, _ in found] != list(range(1, len(found)+1)):
        raise ValueError("Checkpoint history has a gap.")
    return found[-1] if found else (0, None)


def sync_dir(path):
    descriptor = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def save(root, step, binding, params, optimizer):
    import torch
    from safetensors.torch import save_file

    if not params or latest(root)[0] != step-1:
        raise ValueError("Refusing to overwrite or skip a completed checkpoint.")
    tensors = {}
    for name, value in params.items():
        tensors[f"adapter.{name}"] = value.detach().cpu().contiguous()
        states = optimizer.state[value]
        if set(states) != set(STATE) or int(states["step"].item()) != step:
            raise ValueError("Unexpected AdamW state.")
        for key in STATE:
            tensors[f"adam.{key}.{name}"] = states[key].detach().cpu().contiguous()
    if not all(torch.isfinite(t).all() for t in tensors.values()):
        raise ValueError("Refusing non-finite checkpoint tensors.")
    with tempfile.TemporaryDirectory(dir=root, prefix=".pending-") as temp:
        stage = Path(temp)
        path = stage/"state.safetensors"
        save_file(tensors, path)
        write_summary(stage/"manifest.json", {"step": step, "binding": binding, "sha256": digest(path)})
        for p in (path, stage/"manifest.json"):
            with p.open("rb") as f:
                os.fsync(f.fileno())
        sync_dir(stage)
        os.rename(stage, root/f"step-{step:02d}")
        sync_dir(root)


def restore(root, binding, params, optimizer, limit=42):
    import torch
    from safetensors.torch import load_file

    step, entry = latest(root, limit)
    if not entry:
        return 0
    state = entry/"state.safetensors"
    manifest = entry/"manifest.json"
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > 16_000:
        raise ValueError("Invalid checkpoint manifest.")
    if state.is_symlink() or not state.is_file() or state.stat().st_size > 4_000_000:
        raise ValueError("Invalid checkpoint tensor pack.")
    meta = json.loads(manifest.read_text(encoding="utf-8"))
    if meta != {"step": step, "binding": binding, "sha256": digest(state)}:
        raise ValueError("Checkpoint identity or checksum mismatch.")
    packed = load_file(state, device="cpu")
    if len(packed) != len(params)*(len(STATE)+1) or optimizer.state:
        raise ValueError("Expected an empty AdamW optimizer and exact checkpoint tensors.")
    checked = {}
    for name, p in params.items():
        weight = packed[f"adapter.{name}"]
        data = {key: packed[f"adam.{key}.{name}"] for key in STATE}
        for t in (weight, data["exp_avg"], data["exp_avg_sq"]):
            if t.shape != p.shape or t.dtype != p.dtype or not torch.isfinite(t).all():
                raise ValueError("Invalid adapter or optimizer tensor.")
        counter = data["step"]
        if counter.dtype != torch.float32 or counter.ndim != 0 or counter.item() != step:
            raise ValueError("Invalid optimizer counter.")
        checked[name] = (weight, data)
    with torch.no_grad():
        for name, p in params.items():
            p.copy_(checked[name][0])
            optimizer.state[p] = checked[name][1]
    return step


def validation_pair(root, binding, index, compute):
    """Reuse a complete base/adapter loss pair; never count a partial pair."""
    if root.is_symlink() or not 0 <= index < 13:
        raise ValueError("Invalid validation progress location or index.")
    root.mkdir(mode=0o700, exist_ok=True)
    dest = root/f"row-{index:02d}.json"
    if dest.exists() or dest.is_symlink():
        if not dest.is_file() or dest.is_symlink() or dest.stat().st_size > 4096:
            raise ValueError("Invalid validation progress file.")
        saved = json.loads(dest.read_text(encoding="utf-8"))
        if set(saved) != {"binding", "index", "losses"} or saved["binding"] != binding or saved["index"] != index:
            raise ValueError("Validation progress identity mismatch.")
        pair = saved["losses"]
    else:
        pair = list(compute())
        if not valid_pair(pair):
            raise ValueError("Invalid validation losses.")
        with tempfile.TemporaryDirectory(dir=root, prefix=".pending-") as temp:
            path = Path(temp)/"pair.json"
            write_summary(path, {"binding": binding, "index": index, "losses": pair})
            with path.open("rb") as f:
                os.fsync(f.fileno())
            os.link(path, dest)  # exclusive publication; another writer never gets overwritten
            sync_dir(root)
    if not valid_pair(pair):
        raise ValueError("Invalid validation losses.")
    return pair


def valid_pair(pair):
    return isinstance(pair, list) and len(pair) == 2 and all(
        type(loss) in (float, int) and math.isfinite(loss) and loss >= 0 for loss in pair
    )
