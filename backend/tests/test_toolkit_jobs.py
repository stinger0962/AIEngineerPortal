from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.entities import ToolkitJob
from app.services import toolkit_jobs as jobs


@pytest.fixture
def factory(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    ToolkitJob.__table__.create(bind=engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(jobs, "SessionLocal", session)
    monkeypatch.setattr(jobs, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(jobs, "_handlers", {})
    jobs._stop.clear()
    yield session
    jobs._stop.clear()


def _queue(factory, **params):
    with factory() as db:
        return jobs.enqueue(db, "dub", params or {"youtube_url": "u"}).id


def _row(factory, job_id):
    with factory() as db:
        return db.get(ToolkitJob, job_id)


def test_finished_job_records_result_and_cleans_up(factory):
    def handler(ctx):
        ctx.report("voicing", "配音 1/2 句", 1, 2)
        (ctx.workdir / "x").write_text("x")
        return 42

    jobs.register("dub", handler)
    job_id = _queue(factory)
    jobs.run_job(job_id)
    job = _row(factory, job_id)
    assert (job.status, job.result_id, job.stage) == ("done", 42, "voicing")
    assert "voicing" in job.timings
    assert not jobs.work_dir(job_id).exists()


def test_failed_job_keeps_its_files_and_continues_on_retry(factory):
    seen = []

    def handler(ctx):
        saved = ctx.workdir / "paid.txt"
        seen.append(saved.exists())
        saved.write_text("x")
        if len(seen) == 1:
            raise ValueError("余额不足")
        return 7

    jobs.register("dub", handler)
    job_id = _queue(factory)
    jobs.run_job(job_id)
    job = _row(factory, job_id)
    assert (job.status, job.error) == ("failed", "余额不足")

    with factory() as db:
        jobs.retry(db, db.get(ToolkitJob, job_id))
    jobs.run_job(job_id)
    assert _row(factory, job_id).status == "done"
    assert seen == [False, True]


def test_running_job_stops_when_cancelled(factory):
    def handler(ctx):
        with factory() as db:
            jobs.cancel(db, db.get(ToolkitJob, ctx.job_id))
        ctx.report("voicing", "配音")
        raise AssertionError("should have stopped")

    jobs.register("dub", handler)
    job_id = _queue(factory)
    jobs.run_job(job_id)
    assert _row(factory, job_id).status == "cancelled"


@pytest.mark.parametrize("times", [1, 5])
def test_deploys_do_not_use_up_attempts(factory, times):
    """The database goes away before the backend does, so nothing can be written to it."""
    def handler(ctx):
        (ctx.workdir / "paid.txt").write_text("x")
        jobs._stop.set()
        ctx.check()

    jobs.register("dub", handler)
    job_id = _queue(factory)
    for _ in range(times):
        jobs._stop.clear()
        jobs.run_job(job_id)
        jobs.recover()
    job = _row(factory, job_id)
    assert (job.status, job.attempts) == ("queued", 0)
    assert (jobs.work_dir(job_id) / "paid.txt").exists()


def test_a_database_hiccup_does_not_fail_the_job(factory, monkeypatch):
    from sqlalchemy.exc import OperationalError

    def handler(ctx):
        real = ctx.session_factory
        ctx.session_factory = lambda: (_ for _ in ()).throw(OperationalError("x", {}, Exception()))
        ctx.report("voicing", "配音")
        ctx.session_factory = real
        return 1

    jobs.register("dub", handler)
    job_id = _queue(factory)
    jobs.run_job(job_id)
    assert _row(factory, job_id).status == "done"


def test_a_running_row_without_a_thread_is_picked_up_again(factory):
    jobs.register("dub", lambda ctx: 1)
    job_id = _queue(factory)
    with factory() as db:
        db.get(ToolkitJob, job_id).status = "running"
        db.commit()
    assert jobs._next_job_id("light") is None
    assert _row(factory, job_id).status == "running"
    assert jobs._next_job_id("heavy") == job_id


def test_submitting_a_failed_link_again_continues_it(factory):
    jobs.register("dub", lambda ctx: (_ for _ in ()).throw(ValueError("余额不足")))
    job_id = _queue(factory)
    jobs.run_job(job_id)
    assert _queue(factory) == job_id
    assert _row(factory, job_id).status == "queued"


def test_recover_after_a_crash(factory):
    with factory() as db:
        rows = [
            ToolkitJob(tool="dub", params={}, status="running", attempts=1),
            ToolkitJob(tool="dub", params={}, status="running", attempts=jobs.MAX_ATTEMPTS),
            ToolkitJob(tool="dub", params={}, status="running", attempts=1, cancel_requested=True),
            ToolkitJob(tool="dub", params={"upload": "incoming-a/upload.mp4"}, status="queued"),
            ToolkitJob(tool="dub", params={}, status="failed", updated_at=datetime.utcnow() - timedelta(days=30)),
        ]
        db.add_all(rows)
        db.commit()
        ids = [r.id for r in rows]
    for name in [str(i) for i in ids] + ["incoming-a", "incoming-orphan"]:
        (jobs.WORK_DIR / name).mkdir(parents=True)

    jobs.recover()
    assert [_row(factory, i).status for i in ids] == ["queued", "failed", "cancelled", "queued", "failed"]
    assert {p.name for p in jobs.WORK_DIR.iterdir()} == {str(ids[0]), str(ids[1]), str(ids[3]), "incoming-a"}


def test_background_threads_pick_up_queued_jobs(factory):
    import threading

    done = threading.Event()

    def handler(ctx):
        done.set()
        return 1

    jobs.register("dub", handler)
    jobs.start()
    try:
        _queue(factory)
        assert done.wait(3)
    finally:
        jobs.stop()


def test_details_never_show_credentials(factory):
    def handler(ctx):
        raise RuntimeError("proxy http://me:secret@p.webshare.io:80 failed; "
                           "https://api.minimax.io/v1/t2a_v2?GroupId=12345 key sk-proj-abcDEF Bearer tok123")

    jobs.register("dub", handler)
    job_id = _queue(factory)
    jobs.run_job(job_id)
    detail = _row(factory, job_id).detail
    for secret in ("secret", "12345", "abcDEF", "tok123"):
        assert secret not in detail
    assert "webshare" in detail
