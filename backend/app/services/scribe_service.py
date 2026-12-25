"""The sound of a YouTube video, for transcribing it."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional, Tuple

MAX_DURATION_S = 2 * 3600   # transcribing two hours costs about $0.55


def download_audio(
    youtube_url: str, out_dir: str, on_progress: Optional[Callable[[int, int], None]] = None,
) -> Tuple[str, str]:
    """yt-dlp bestaudio -> 16kHz mono mp3 at out_dir/scribe.mp3 (via Webshare proxy
    with exit-IP rotation on bot-detection). Returns (title, audio_path)."""
    from app.services import ytdlp_util
    from app.services.toolkit_jobs import JobCancelled, JobInterrupted

    ytdlp_util.probe(youtube_url, MAX_DURATION_S)
    try:
        info = ytdlp_util.download(
            youtube_url,
            {
                "format": "bestaudio/best",
                "outtmpl": str(Path(out_dir) / "scribe.%(ext)s"),
                "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
                "postprocessor_args": ["-ar", "16000", "-ac", "1"],
            },
            on_progress,
        )
    except (JobCancelled, JobInterrupted):
        raise
    except Exception as exc:
        raise ValueError(ytdlp_util.explain(exc)) from exc

    mp3 = Path(out_dir) / "scribe.mp3"
    if not mp3.exists():
        raise ValueError("声音下载失败，请点“重试”。")
    return (info.get("title") or "YouTube 视频").strip(), str(mp3)
