import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mlx_preflight as pre


class PreflightTests(unittest.TestCase):
    def make_data(self, directory):
        row = {"messages": [{"role": role, "content": "synthetic"} for role in ("system", "user", "assistant")]}
        for name, count in (("train", 15), ("valid", 6)):
            (directory / f"{name}.jsonl").write_text((json.dumps(row) + "\n") * count, encoding="utf-8")

    def test_current_cpu_cannot_emit_apple_training_command(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pre.platform, "system", return_value="Linux"), patch.object(pre.platform, "machine", return_value="x86_64"), patch.object(pre.shutil, "which", return_value=None):
            directory = Path(tmp)
            self.make_data(directory)
            output = io.StringIO()
            with patch.object(sys, "argv", ["preflight", "--data", tmp]), contextlib.redirect_stdout(output):
                pre.main()
            result = json.loads(output.getvalue())
            self.assertIn("not-apple-silicon", result["reasons"])
            self.assertNotIn("command", result)

    def test_candidate_train_plan_is_local_only_and_does_not_execute(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pre.platform, "system", return_value="Darwin"), patch.object(pre.platform, "machine", return_value="arm64"), patch.object(pre.subprocess, "check_output", return_value=str(32 * 1024**3)) as hardware, patch.object(pre.importlib.metadata, "version", return_value="test-only"), patch.object(pre.shutil, "which", return_value="/tmp/tools/mlx_lm.lora"), patch.object(pre, "weights_verified", return_value=True):
            directory = Path(tmp)
            self.make_data(directory)
            adapter = directory / "new-adapter"
            output = io.StringIO()
            with patch.object(sys, "argv", ["preflight", "--data", tmp, "--model", tmp, "--adapter", str(adapter)]), contextlib.redirect_stdout(output):
                pre.main()
            result = json.loads(output.getvalue())
            self.assertEqual(result["status"], "preflight-passed")
            self.assertIn("--mask-prompt", result["command"])
            self.assertIn(str(adapter), result["command"])
            hardware.assert_called_once_with(["/usr/sbin/sysctl", "-n", "hw.memsize"], text=True)
            self.assertFalse(adapter.exists())

    def test_wrong_size_weights_fail_before_creating_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "model.safetensors").write_bytes(b"fake")
            self.assertFalse(pre.weights_verified(root))


if __name__ == "__main__":
    unittest.main()
