import importlib.util
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path

from resume_qwen15 import latest, restore, save, validation_pair

RUNTIME = all(importlib.util.find_spec(name) for name in ("torch", "safetensors"))


@unittest.skipUnless(RUNTIME, "Run with the offline training virtualenv for tensor tests.")
class ResumableAdamWTest(unittest.TestCase):
    def setUp(self):
        import torch

        self.torch = torch
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.binding = {"protocol": "small-test", "indices": [9, 4, 2, 0]}

    def new(self):
        p = self.torch.nn.Parameter(self.torch.tensor([0.4, 0.2], dtype=self.torch.float32))
        return {"q_proj.lora_A": p}, self.torch.optim.AdamW([p], lr=0.001)

    def step(self, params, opt, index):
        opt.zero_grad(set_to_none=True)
        p = params["q_proj.lora_A"]
        ((p * (index + 1) - 0.3).square().sum()).backward()
        opt.step()

    def test_resume_is_exact_without_repeating_a_step(self):
        straight, ref = self.new()
        for index in self.binding["indices"]:
            self.step(straight, ref, index)
        first, opt = self.new()
        for i, index in enumerate(self.binding["indices"][:2], 1):
            self.step(first, opt, index)
            save(self.root, i, self.binding, first, opt)
        (self.root/".pending-interrupt").mkdir()
        started, resumed = self.new()
        done = restore(self.root, self.binding, started, resumed)
        self.assertEqual(done, 2)
        for i, index in enumerate(self.binding["indices"][done:], done+1):
            self.step(started, resumed, index)
            save(self.root, i, self.binding, started, resumed)
        actual, expected = started["q_proj.lora_A"], straight["q_proj.lora_A"]
        self.assertTrue(self.torch.equal(actual, expected))
        self.assertTrue(all(self.torch.equal(v, ref.state[expected][key])
                            for key, v in resumed.state[actual].items()))
        self.assertEqual(latest(self.root)[0], 4)

    def test_wrong_identity_and_corrupt_state_are_not_recovered(self):
        first, opt = self.new()
        self.step(first, opt, 9)
        save(self.root, 1, self.binding, first, opt)
        with self.assertRaisesRegex(ValueError, "overwrite"):
            save(self.root, 1, self.binding, first, opt)
        dest, dest_opt = self.new()
        with self.assertRaisesRegex(ValueError, "identity or checksum"):
            restore(self.root, {"protocol": "other"}, dest, dest_opt)
        self.assertFalse(dest_opt.state)
        state = self.root/"step-01/state.safetensors"
        state.write_bytes(state.read_bytes()+b"x")
        with self.assertRaisesRegex(ValueError, "identity or checksum"):
            restore(self.root, self.binding, dest, dest_opt)
        self.assertFalse(dest_opt.state)

    def test_gap_is_not_treated_as_completed(self):
        (self.root/"step-02").mkdir()
        with self.assertRaisesRegex(ValueError, "gap"):
            latest(self.root)


class CompletionGateTest(unittest.TestCase):
    def test_partial_run_cannot_enter_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"checkpoints"/"step-01").mkdir(parents=True)
            out = root/"separate"
            script = Path(__file__).with_name("cpu_lora_qwen15.py")
            result = subprocess.run([sys.executable, str(script), "--model", "unused", "--data", "unused",
                                     "--output", str(root), "--steps", "42", "--finalize-to", str(out)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("requires all 42 durable checkpoints", result.stderr)
            self.assertFalse(out.exists())


class ValidationProgressTest(unittest.TestCase):
    def test_completed_pair_is_not_recomputed_or_accepted_for_other_weights(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            identity = {"state": "first"}
            self.assertEqual(validation_pair(root, identity, 3, lambda: [1.1, 0.9]), [1.1, 0.9])
            self.assertEqual(validation_pair(root, identity, 3, lambda: self.fail("recomputed")), [1.1, 0.9])
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                validation_pair(root, {"state": "different"}, 3, lambda: self.fail("recomputed"))

    def test_interrupted_or_nonfinite_pair_does_not_publish(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "Invalid validation losses"):
                validation_pair(root, {}, 2, lambda: [float("nan"), 0])
            self.assertFalse((root/"row-02.json").exists())
            (root/".pending-interrupted").mkdir()
            self.assertEqual(validation_pair(root, {}, 2, lambda: [0.4, 0.2]), [0.4, 0.2])


if __name__ == "__main__":
    unittest.main()
