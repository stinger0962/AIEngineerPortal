import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("bge_reader",Path(__file__).with_name("rank-reviewed-bge.py"))
bge=importlib.util.module_from_spec(spec)
spec.loader.exec_module(bge)


class RankReviewed(unittest.TestCase):
    def test_missing_tokenizer_is_not_guessed(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            (path/"model.safetensors").touch()
            with self.assertRaisesRegex(ValueError,"tokenizer.json"):
                bge.preflight(path)

    def test_wider_pool_and_fixed_pool_reuse_scores_but_never_share_candidates(self):
        a=[{"id":key,"text":key.upper()} for key in ["x","y","z"]]
        result=bge.rank({"id":"q","query":"文","allReviewed":a,"fixedLexicalTop4":[a[0],a[2]]},
            lambda pairs: [1,5,3] if pairs==[("文","X"),("文","Y"),("文","Z")] else [])
        self.assertEqual(result["allReviewed"],["y","z","x"])
        self.assertEqual(result["fixedLexicalTop4"],["z","x"])
