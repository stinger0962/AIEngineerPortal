"""进程内定时器：到点以子进程运行更新任务，算完即释放内存（线上只有 2GB）。"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import sys
from datetime import datetime, timedelta, timezone

from app.core.config import Settings

logger = logging.getLogger(__name__)
CST = timezone(timedelta(hours=8))
# 北京时间：09:10 取隔夜公布的两融与 ETF 份额；18:30 取当日收盘；21:30 兜底重试。
RUN_TIMES = ((9, 10), (18, 30), (21, 30))
RETRY_DELAY = 15 * 60  # 运行失败（多为首次回填没取全）后不等到下一个时点
RUN_TIMEOUT = 40 * 60  # 所有数据源都超时重试时也要能走完，两次运行至少相隔 3 小时


def next_run(now: datetime) -> datetime:
    local = now.astimezone(CST)
    for offset in (0, 1):
        for hour, minute in RUN_TIMES:
            candidate = (local + timedelta(days=offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)
            if candidate > local:
                return candidate
    raise AssertionError("unreachable")


async def run_update() -> int:
    process = await asyncio.create_subprocess_exec(sys.executable, "-m", "app.services.sentiment.update")
    try:
        return await asyncio.wait_for(process.wait(), RUN_TIMEOUT)
    except BaseException:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        raise


async def _loop() -> None:
    await asyncio.sleep(60)  # 让容器先通过健康检查
    while True:
        code = 1
        try:
            code = await run_update()
            logger.info("sentiment update exited with %s", code)
        except Exception:
            logger.exception("sentiment update failed")
        wait = (next_run(datetime.now(timezone.utc)) - datetime.now(timezone.utc)).total_seconds()
        await asyncio.sleep(min(wait, RETRY_DELAY) if code else wait)


def start_scheduler(settings: Settings) -> asyncio.Task | None:
    return asyncio.create_task(_loop()) if settings.sentiment_enabled else None


async def stop_scheduler(task: asyncio.Task | None) -> None:
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
