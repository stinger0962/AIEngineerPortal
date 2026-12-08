"""Check that a pinned workflow can render without passing labels to the model."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from eval_qwen15_e4 import pinned_prompts


class EvalInputs(unittest.TestCase):
    def test_scope_uses_only_pinned_rows_and_sanitizes_passages(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "visible.jsonl"
            fixed = {k: "trusted" for k in ("id", "title", "chapter", "edition", "excerpt", "rights")}
            rows = [
                {"id": "skip", "question": "excluded"},
                {"id": "use", "question": "permitted", "context": [{**fixed, "url": "audit-only"}],
                 "expected": {"decision": "answer", "answer": "target that must not be transmitted"}},
            ]
            content = "".join(json.dumps(row) + "\n" for row in rows).encode()
            path.write_bytes(content)
            sha = hashlib.sha256(content).hexdigest()
            [(id_, messages)] = pinned_prompts(path, sha, ("use",), 2)
            self.assertEqual(id_, "use")
            self.assertEqual([m["role"] for m in messages], ["system", "user"])
            self.assertEqual(json.loads(messages[1]["content"]),
                             {"question": "permitted", "passages": [fixed]})
            with self.assertRaisesRegex(ValueError, "Unexpected visible"):
                pinned_prompts(path, sha, ("miss",), 2)
            path.write_bytes(content + b"\n")
            with self.assertRaisesRegex(ValueError, "pinned visible workflow"):
                pinned_prompts(path, sha, ("use",), 2)
