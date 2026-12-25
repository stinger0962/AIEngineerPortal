from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.entities import ToolkitHealth
from app.services import download_check as svc


@pytest.fixture
def world(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    ToolkitHealth.__table__.create(bind=engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)
    mails = []
    monkeypatch.setattr("app.services.sentiment.mailer.send", lambda settings, message, key=None: mails.append(message))
    settings = SimpleNamespace(sentiment_owner_email="o@example.com", sentiment_mail_from="s@example.com", sentiment_resend_key="k")
    return SimpleNamespace(session=session, mails=mails, settings=settings,
                           run=lambda: svc.run_once(settings, session))


def test_owner_is_mailed_once_after_two_failures(world, monkeypatch):
    def broken():
        raise RuntimeError("http://user:secret@p.webshare.io refused")

    monkeypatch.setattr(svc, "check_download", broken)
    assert world.run() == {"ok": False, "failures": 1} and world.mails == []
    world.run()
    world.run()
    assert len(world.mails) == 1
    assert "yt-dlp" in world.mails[0]["text"] and "secret" not in world.mails[0]["text"]

    monkeypatch.setattr(svc, "check_download", lambda: None)
    assert world.run() == {"ok": True, "failures": 0}
    monkeypatch.setattr(svc, "check_download", broken)
    world.run()
    world.run()
    assert len(world.mails) == 2


def test_a_lost_mail_is_sent_the_next_day(world, monkeypatch):
    monkeypatch.setattr(svc, "check_download", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    monkeypatch.setattr("app.services.sentiment.mailer.send", lambda *a, **k: (_ for _ in ()).throw(OSError("resend is down")))
    world.run()
    with pytest.raises(OSError):
        world.run()
    sent = []
    monkeypatch.setattr("app.services.sentiment.mailer.send", lambda settings, message, key=None: sent.append(message))
    world.run()
    world.run()
    assert len(sent) == 1


def test_runs_once_a_day(world, monkeypatch):
    monkeypatch.setattr(svc, "check_download", lambda: None)
    assert svc._due(world.session)
    world.run()
    assert not svc._due(world.session)
    monkeypatch.setattr(svc, "_EVERY", svc.timedelta(0))
    assert svc._due(world.session)


def test_only_production_checks(monkeypatch):
    svc.start(SimpleNamespace(app_env="development"))
    assert svc._stop is None
