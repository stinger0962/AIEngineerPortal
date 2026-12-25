"""Ingestion layer: turn pasted text or a web page into clean text. (YouTube videos go
through transcript_service.)

Each adapter has the signature value -> (title, text). Adding a new source
later means registering one more adapter; nothing downstream changes.
"""
from __future__ import annotations

import codecs
import os
import re
import zlib
from urllib.parse import urlparse
from typing import Optional, Tuple, Union

MIN_CONTENT_CHARS = 200

# Parsing a page takes about 25 times its size in memory, and the server is small.
MAX_PAGE_BYTES = 10_000_000
_CHARSET_RE = re.compile(rb"""charset\s*=\s*["']?\s*([\w-]+)""", re.IGNORECASE)


class NotAPage(ValueError):
    def __init__(self) -> None:
        super().__init__("这个链接是文件，或者内容太大，没法当网页读。请复制正文后用「文本」输入。")

# WeChat (and some publishers) serve an anti-bot page to datacenter IPs. Fetching
# through the Webshare residential proxy returns the real article. WeChat
# additionally requires a MicroMessenger (WeChat in-app browser) User-Agent.
_WECHAT_HOSTS = ("mp.weixin.qq.com",)

# X / Twitter is a JavaScript SPA — a plain fetch returns a "JavaScript is
# disabled" shell, not the post. The fxtwitter/vxtwitter embed APIs return a
# tweet's text without auth. (X long-form Articles still require login.)
_X_HOSTS = {"x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
_WECHAT_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.0"
)
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _ingest_text(value: str) -> Tuple[str, str]:
    """Pasted text: use as-is. Title is inferred later by Claude."""
    return "", value.strip()


def _webshare_proxy_url() -> Optional[str]:
    """Return the Webshare residential proxy URL if credentials are configured."""
    user = os.getenv("WEBSHARE_PROXY_USERNAME", "")
    password = os.getenv("WEBSHARE_PROXY_PASSWORD", "")
    if user and password:
        return f"http://{user}:{password}@p.webshare.io:80"
    return None


def _looks_like_page(content_type: str, data: bytes) -> bool:
    """Judged by the first bytes too: servers do send pages under a wrong type."""
    start = data[:4096].replace(b"\0", b"").lower()
    if b"<html" in start or b"<!doctype html" in start:
        return True
    kind = content_type.split(";")[0].strip().lower()
    if kind and not kind.startswith("text/") and "html" not in kind and "xml" not in kind:
        return False
    return data.startswith(b"\x1f\x8b") or b"\0" not in data[:2000]


def _page(content_type: str, data: bytes) -> Union[str, bytes]:
    """The page, unless it is a video, a PDF or anything else that isn't one. Decoded
    here when it declares its encoding: trafilatura only guesses, and one broken
    character in a GBK page makes it give up on the whole text."""
    if data.startswith(b"\x1f\x8b") and _looks_like_page(content_type, data):
        try:
            data = zlib.decompressobj(31).decompress(data, MAX_PAGE_BYTES + 1)
        except zlib.error as exc:
            raise NotAPage() from exc
    if len(data) > MAX_PAGE_BYTES or not _looks_like_page(content_type, data):
        raise NotAPage()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    declared = _CHARSET_RE.search(content_type.encode()) or _CHARSET_RE.search(data[:2048])
    name = declared.group(1).decode().lower() if declared else ""
    if not name.startswith("gb") or _is_utf8(data):
        return data
    return data.decode("gb18030", errors="replace")


def _is_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _fetch_direct(url: str) -> Union[str, bytes, None]:
    """Fetch a page without the proxy. None when the site refuses or doesn't answer."""
    from trafilatura.downloads import fetch_response

    response = fetch_response(url)
    if not response or response.status != 200 or not response.data:
        return None
    return _page((response.headers or {}).get("content-type", ""), response.data)


def _fetch_via_proxy(url: str, user_agent: str) -> Union[str, bytes, None]:
    """Fetch a page through the Webshare residential proxy, which is paid by the byte:
    stop as soon as it turns out to be something else."""
    proxy = _webshare_proxy_url()
    if not proxy:
        return None
    import httpx

    try:
        with httpx.Client(
            proxy=proxy,
            headers={"User-Agent": user_agent},
            timeout=30.0,
            follow_redirects=True,
        ) as client, client.stream("GET", url) as resp:
            if resp.status_code != 200:
                return None
            content_type, data = resp.headers.get("content-type", ""), bytearray()
            for chunk in resp.iter_bytes(65536):
                data += chunk
                if len(data) > MAX_PAGE_BYTES or not _looks_like_page(content_type, bytes(data[:4096])):
                    break
    except Exception:
        return None
    return _page(content_type, bytes(data)) if data else None


def _host(url: str) -> str:
    """Return the lowercased host of a URL (tolerant of missing scheme)."""
    try:
        return (urlparse(url if "://" in url else "https://" + url).netloc or "").lower()
    except Exception:
        return ""


def _ingest_x(url: str) -> Tuple[str, str]:
    """Fetch a tweet's text via the fxtwitter/vxtwitter embed API (no auth).

    X long-form Articles (x.com/i/article/...) can't be extracted without login —
    the embed API returns empty text or just the article link, so we raise a
    clear, actionable error instead of summarizing junk.
    """
    import httpx

    match = re.search(r"(?:x\.com|twitter\.com)/([^?#]+)", url)
    if not match:
        raise ValueError("无法识别的 X 链接。")
    path = match.group(1).strip("/")

    data = None
    for api_host in ("api.fxtwitter.com", "api.vxtwitter.com"):
        try:
            resp = httpx.get(
                f"https://{api_host}/{path}",
                timeout=20.0,
                follow_redirects=True,
                headers={"User-Agent": _BROWSER_UA},
            )
            if resp.status_code == 200:
                data = resp.json()
                break
        except Exception:
            continue
    if not data:
        raise ValueError("无法获取该 X 内容，请稍后重试，或改用「文本」输入。")

    tweet = data.get("tweet") or data
    text = (tweet.get("text") or "").strip()

    # X Article: text is empty or just points at /i/article/...
    if not text or "/i/article/" in text:
        raise ValueError(
            "无法提取 X 长文（Article）正文 —— 这类内容需要登录才能访问。"
            "请打开文章，复制正文后用「文本」输入。"
        )

    author = ""
    a = tweet.get("author")
    if isinstance(a, dict):
        author = (a.get("name") or a.get("screen_name") or "").strip()
    title = f"{author} 的 X 推文" if author else "X 推文"
    return title, text


def _ingest_web(url: str) -> Tuple[str, str]:
    """Fetch a web article and extract its main text via trafilatura.

    Strategy:
    - X / Twitter: use the fxtwitter embed API (the page itself is a JS shell).
    - WeChat URLs: fetch via residential proxy + MicroMessenger UA (datacenter
      IPs get an anti-bot page; only a residential IP sees the article).
    - Other URLs: direct fetch first (fast, no proxy bandwidth); if that yields
      nothing usable, retry through the proxy (handles other IP-blocked sites).
    """
    import trafilatura

    if _host(url) in _X_HOSTS:
        return _ingest_x(url)

    is_wechat = any(host in url for host in _WECHAT_HOSTS)

    refusal: Optional[NotAPage] = None
    if is_wechat:
        html = _fetch_via_proxy(url, _WECHAT_UA)
    else:
        try:
            html = _fetch_direct(url)
        except NotAPage as exc:  # or an answer meant for data centres: the proxy will tell
            html, refusal = None, exc

    text = trafilatura.extract(html, include_comments=False, include_tables=False) if html else None

    # Proxy fallback for non-WeChat sites that block datacenter IPs.
    if (not text or not text.strip()) and not is_wechat:
        proxied = _fetch_via_proxy(url, _BROWSER_UA)
        if proxied:
            html = proxied
            text = trafilatura.extract(html, include_comments=False, include_tables=False)

    if not html and refusal:
        raise refusal
    if not html:
        raise ValueError("打不开这个网页。请检查链接，或复制正文后用「文本」输入。")
    if not text or not text.strip() or text.count("\ufffd") * 50 > len(text):
        raise ValueError("没能从这个网页读出正文。请复制正文后用「文本」输入。")

    # JS-only shells (e.g. X/SPA "enable JavaScript" pages) extract to a short
    # boilerplate blurb that would otherwise be summarized into nonsense.
    stripped = text.strip()
    low = stripped.lower()
    if len(stripped) < 800 and (
        "javascript is disabled" in low
        or "javascript is not available" in low
        or "enable javascript" in low
        or "请启用 javascript" in low
    ):
        raise ValueError(
            "该页面需要 JavaScript 才能加载内容，无法直接提取。"
            "请复制正文后用「文本」输入。"
        )

    title = ""
    try:
        meta = trafilatura.extract_metadata(html)
        if meta and getattr(meta, "title", None):
            title = meta.title
    except Exception:
        title = ""
    return title, stripped


def ingest(source_type: str, value: str) -> Tuple[str, str]:
    """Dispatch to the right adapter and enforce a minimum content length.

    Returns (title, clean_text). Raises ValueError on failure or too-short content.
    """
    if source_type == "text":
        title, text = _ingest_text(value)
    elif source_type == "web":
        title, text = _ingest_web(value)
    else:
        raise ValueError(f"Unknown source type: {source_type}")

    require_enough(text)
    return title, text


def require_enough(text: str) -> None:
    if len(text.strip()) < MIN_CONTENT_CHARS:
        raise ValueError(f"内容太短，至少要 {MIN_CONTENT_CHARS} 字才值得总结。")
