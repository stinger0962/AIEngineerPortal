import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cpu_lora_qwen15 as runner


class TrainerIsolationTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        content = b'{"messages": []}\n'
        for name in ("train.jsonl", "valid.jsonl"):
            (self.root / name).write_bytes(content)
        mock = patch.object(runner, "TRAINER_FILES", {
            n: (1, hashlib.sha256(content).hexdigest()) for n in ("train.jsonl", "valid.jsonl")
        })
        mock.start()
        self.addCleanup(mock.stop)

    def test_accepts_two_exact_files(self):
        self.assertEqual(runner.read_trainer(self.root), ([{"messages": []}], [{"messages": []}]))

    def test_rejects_holdout_in_training_folder(self):
        (self.root / "test.jsonl").touch()
        with self.assertRaisesRegex(ValueError, "without holdout"):
            runner.read_trainer(self.root)

    def test_rejects_tampering_and_symlinks(self):
        row = self.root / "train.jsonl"
        row.write_text('{"messages": ["x"]}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "input mismatch"):
            runner.read_trainer(self.root)
        row.unlink()
        row.symlink_to(self.root / "valid.jsonl")
        with self.assertRaisesRegex(ValueError, "regular file"):
            runner.read_trainer(self.root)


class CommandLineTest(unittest.TestCase):
    def test_help_does_not_load_model(self):
        result = subprocess.run([sys.executable, str(Path(runner.__file__)), "--help"],
                                capture_output=True, text=True, check=True)
        for flag in ("--model", "--data", "--output", "--steps"):
            self.assertIn(flag, result.stdout)


    def test_full_epoch_cannot_use_smoke_validation(self):
        result = subprocess.run([sys.executable, str(Path(runner.__file__)),
                                 "--model", "unused", "--data", "unused", "--output", "unused",
                                 "--steps", "42", "--smoke-validation"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("A full epoch must validate all rows", result.stderr)


class ModelPinTest(unittest.TestCase):
    def test_gguf_or_tampered_weights_cannot_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            metadata = root / "qwen15-hf-assets.json"
            weights = root / "model.safetensors"
            valid = b"test-only fixture"
            sha = hashlib.sha256(valid).hexdigest()
            metadata.write_text(json.dumps({
                "revision": runner.MODEL_REVISION,
                "weightsBytes": len(valid),
                "sha256": {"model.safetensors": sha},
            }), encoding="utf-8")
            with patch.object(runner, "HERE", root):
                (root / "model.gguf").write_bytes(valid)
                with self.assertRaisesRegex(ValueError, "regular file"):
                    runner.check_model(root)
                weights.write_bytes(valid)
                self.assertEqual(runner.check_model(root), sha)
                weights.write_bytes(b"invalid")
                with self.assertRaisesRegex(ValueError, "asset mismatch"):
                    runner.check_model(root)


if __name__ == "__main__":
    unittest.main()
