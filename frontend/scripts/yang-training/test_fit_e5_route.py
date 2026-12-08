import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("fit_e5_route_lora",
    Path(__file__).with_name("fit-e5-route-lora.py"))
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


class FixedChoices:
    def __init__(self):
        self.messages = []

    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
        self.messages.append(messages)
        return [2, 3] if add_generation_prompt else [2, 3, *self.encode(messages[-1]["content"], False), 4]

    def encode(self, value, add_special_tokens=False):
        return [7 if value == "A" else 8]


class RouteTest(unittest.TestCase):
    def test_expected_route_is_not_part_of_the_model_input(self):
        row = {"question":"一段題目","passages":[],"label":"no_answer"}
        tokenizer = FixedChoices()
        ids, choices, label = route.render(row, tokenizer)
        self.assertEqual((ids,choices,label),([2,3],[7,8],1))
        self.assertNotIn("no_answer",str(tokenizer.messages))
        row["label"]="supported_lookup"
        self.assertEqual(route.render(row, tokenizer),([2,3],[7,8],0))
        with self.assertRaisesRegex(ValueError,"metadata"):
            route.render({**row,"passages":[{"expected":"not allowed"}]},tokenizer)

    def test_only_exact_pinned_train_bytes_are_read(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            train=b"{}\n"*49
            (root/"train.jsonl").write_bytes(train)
            (root/"valid.jsonl").write_bytes(b"not read by the fit")
            with patch.object(route,"TRAIN",hashlib.sha256(train).hexdigest()):
                self.assertEqual(len(route.training_only(root)),49)
                (root/"heldout.jsonl").touch()
                with self.assertRaisesRegex(ValueError,"pinned route training"):
                    route.training_only(root)
                (root/"heldout.jsonl").unlink()
                (root/"train.jsonl").write_bytes(train+b" ")
                with self.assertRaisesRegex(ValueError,"Unrecognized bytes"):
                    route.training_only(root)
