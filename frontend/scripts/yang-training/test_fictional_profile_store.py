from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from fictional_profile_store import FictionalProfileStore, StaleVersion


class FictionalProfileTest(unittest.TestCase):
    def test_persistent_isolation_update_delete_and_stale_write(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "local-synthetic.sqlite"
            with closing(sqlite3.connect(path)) as first, closing(sqlite3.connect(path)) as refreshed:
                a = FictionalProfileStore(first)
                b = FictionalProfileStore(refreshed)
                initial = a.change("fictional-A", "food_preference", "avoid-soy", expected_revision=0, confirmed=True)
                self.assertEqual(b.effective("fictional-A"), {"food_preference": "avoid-soy"})
                self.assertEqual(b.effective("fictional-B"), {})
                updated = b.change("fictional-A","food_preference","avoid-egg",expected_revision=initial.revision,confirmed=True)
                self.assertEqual(a.effective("fictional-A"), {"food_preference": "avoid-egg"})
                with self.assertRaises(StaleVersion):
                    a.change("fictional-A","food_preference","avoid-soy",expected_revision=initial.revision,confirmed=True)
                tombstone = a.change("fictional-A","food_preference",None,expected_revision=updated.revision,confirmed=True)
                self.assertIsNone(tombstone.value)
                self.assertEqual(b.effective("fictional-A"), {})
            with closing(sqlite3.connect(path)) as reopen:
                service = FictionalProfileStore(reopen)
                self.assertEqual(service.effective("fictional-A"), {})
                self.assertEqual(service.slot("fictional-A","food_preference").revision,3)
                with self.assertRaises(StaleVersion):
                    service.change("fictional-A","food_preference","avoid-egg",expected_revision=0,confirmed=True)
                self.assertEqual(reopen.execute("SELECT value FROM demo_memory").fetchall(),[(None,)])

    def test_confirmation_allowlist_and_user_input_rejection(self):
        with closing(sqlite3.connect(":memory:")) as db:
            store=FictionalProfileStore(db)
            for owner,field,value,confirm in [
                ("real-user", "food_preference","avoid-egg", True),
                ("fictional-A", "symptom","example", True),
                ("fictional-A", "food_preference","raw transcript", True),
                ("fictional-A", "food_preference","avoid-soy", False),
                ("fictional-A", "food_preference","avoid-soy", 1),
            ]:
                with self.subTest(owner=owner,field=field,value=value), self.assertRaises(ValueError):
                    store.change(owner,field,value,expected_revision=0,confirmed=confirm)
            self.assertEqual(store.effective("fictional-A"),{})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM demo_memory").fetchone()[0],0)
