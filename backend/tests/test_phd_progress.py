from contextlib import contextmanager
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1.routes import phd_progress as progress
from app.core.config import Settings

SYNTHETIC_CODE = "qa_only_not_a_real_access_token_" * 2
URL = "/api/v1/phd-progress"


class PhdProgressTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        progress.PhdProgressRecord.__table__.create(self.engine)
        self.settings = Settings(phd_progress_access_token=SecretStr(SYNTHETIC_CODE))

    @contextmanager
    def client(self):
        app = FastAPI()
        app.include_router(progress.router, prefix="/api/v1")

        def session():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[progress.get_db] = session
        with patch.object(progress, "get_settings", return_value=self.settings), TestClient(app) as client:
            yield client

    def test_disabled_and_anonymous_cannot_read_or_write(self):
        with self.client() as client:
            for method, route, body in [("GET", URL, None), ("PUT", URL + "/prepare", {"status": "done"})]:
                res = client.request(method, route, json=body)
                self.assertEqual(res.status_code, 401)
                self.assertIn("no-store", res.headers["Cache-Control"])
            self.settings.phd_progress_access_token = SecretStr("")
            self.assertEqual(client.get(URL).status_code, 503)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(progress.PhdProgressRecord, "prepare"))

    def test_two_sessions_share_one_archive_and_skip_can_change(self):
        headers = {"Authorization": "Bearer " + SYNTHETIC_CODE}
        with self.client() as mobile:
            self.assertEqual(mobile.get(URL, headers=headers).json(), {"entries": []})
            skipped = mobile.put(URL + "/prepare", json={"status": "skip"}, headers=headers)
            self.assertEqual(skipped.status_code, 200)
        with self.client() as desktop:
            first = desktop.get(URL, headers=headers)
            self.assertEqual(first.json()["entries"], [skipped.json()])
            self.assertEqual(first.headers["Vary"], "Authorization")
            self.assertIn("no-store", first.headers["Cache-Control"])
            self.assertEqual(desktop.put(URL + "/talk", json={"status": "doing"}, headers=headers).status_code, 200)
            self.assertEqual(desktop.put(URL + "/prepare", json={"status": "done"}, headers=headers).status_code, 200)
            self.assertEqual({e["stage"]: e["status"] for e in desktop.get(URL, headers=headers).json()["entries"]},
                             {"prepare": "done", "talk": "doing"})

    def test_rejects_unknown_steps_statuses_and_case_text(self):
        with self.client() as client:
            headers = {"Authorization": "Bearer " + SYNTHETIC_CODE}
            for stage, payload in [
                ("other", {"status": "done"}), ("talk", {"status": "unknown"}),
                ("talk", {"status": "done", "notes": "synthetic case notes"}),
            ]:
                self.assertEqual(client.put(URL + "/" + stage, json=payload, headers=headers).status_code, 422)
            self.assertEqual(client.get(URL, headers=headers).json()["entries"], [])
