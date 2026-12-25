import pytest


def test_ingest_text_passthrough():
    from app.services.ingestion_service import ingest
    long_text = "你好世界。" * 60  # > 200 chars
    title, text = ingest("text", long_text)
    assert title == ""
    assert "你好世界" in text


def test_ingest_too_short_raises():
    from app.services.ingestion_service import ingest
    with pytest.raises(ValueError, match="太短"):
        ingest("text", "太短了")


def test_ingest_unknown_type_raises():
    from app.services.ingestion_service import ingest
    with pytest.raises(ValueError, match="Unknown source type"):
        ingest("pdf", "whatever")


def test_ingest_web_uses_trafilatura(monkeypatch):
    import app.services.ingestion_service as ing
    monkeypatch.setattr(ing, "_ingest_web", lambda url: ("Web Title", "网页正文。" * 80))
    title, text = ing.ingest("web", "https://example.com/article")
    assert title == "Web Title"
    assert "网页正文" in text


def test_ingest_web_empty_extraction_raises(monkeypatch):
    import app.services.ingestion_service as ing
    import trafilatura
    monkeypatch.setattr(ing, "_fetch_direct", lambda url: b"<html></html>")
    monkeypatch.setattr(trafilatura, "extract", lambda *a, **k: None)
    monkeypatch.setattr(ing, "_fetch_via_proxy", lambda url, ua: None)  # proxy also yields nothing
    with pytest.raises(ValueError, match="没能从这个网页"):
        ing._ingest_web("https://example.com/x")


def test_ingest_web_wechat_uses_proxy(monkeypatch):
    """WeChat URLs fetch through the proxy (with MicroMessenger UA), then extract."""
    import app.services.ingestion_service as ing
    import trafilatura

    calls = {}

    def fake_proxy(url, user_agent):
        calls["url"] = url
        calls["ua"] = user_agent
        return "<html>fake wechat html</html>"

    monkeypatch.setattr(ing, "_fetch_via_proxy", fake_proxy)
    monkeypatch.setattr(trafilatura, "extract", lambda *a, **k: "微信文章正文。" * 50)
    monkeypatch.setattr(trafilatura, "extract_metadata", lambda html: None)

    title, text = ing._ingest_web("https://mp.weixin.qq.com/s?__biz=abc&mid=123")
    assert "微信文章正文" in text
    assert "MicroMessenger" in calls["ua"]   # WeChat UA was used
    assert "mp.weixin.qq.com" in calls["url"]


def test_ingest_web_falls_back_to_proxy(monkeypatch):
    """Non-WeChat site: if direct fetch yields nothing, retry through the proxy."""
    import app.services.ingestion_service as ing
    import trafilatura

    monkeypatch.setattr(ing, "_fetch_direct", lambda url: None)  # direct fails
    monkeypatch.setattr(ing, "_fetch_via_proxy", lambda url, ua: "<html>proxied</html>")
    monkeypatch.setattr(trafilatura, "extract", lambda *a, **k: "代理获取的正文。" * 50)
    monkeypatch.setattr(trafilatura, "extract_metadata", lambda html: None)

    title, text = ing._ingest_web("https://example.com/blocked-article")
    assert "代理获取的正文" in text


def test_ingest_x_tweet_via_fxtwitter(monkeypatch):
    """X/Twitter URLs fetch tweet text via the fxtwitter embed API."""
    import app.services.ingestion_service as ing
    from unittest.mock import MagicMock
    import httpx

    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"tweet": {"text": "这是一条推文。" * 30, "author": {"name": "某人"}}}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: resp)

    title, text = ing._ingest_web("https://x.com/foo/status/123")
    assert "某人" in title
    assert "这是一条推文" in text


def test_ingest_x_article_raises(monkeypatch):
    """X long-form Articles can't be extracted → clear error, not junk."""
    import app.services.ingestion_service as ing
    from unittest.mock import MagicMock
    import httpx

    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"tweet": {"text": "http://x.com/i/article/999", "author": {"name": "某人"}}}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: resp)

    with pytest.raises(ValueError, match="长文"):
        ing._ingest_web("https://x.com/foo/status/123")


def test_ingest_web_js_shell_raises(monkeypatch):
    """A JavaScript-only shell page must error, not be summarized into nonsense."""
    import app.services.ingestion_service as ing
    import trafilatura

    monkeypatch.setattr(ing, "_fetch_direct", lambda url: b"<html>shell</html>")
    monkeypatch.setattr(
        trafilatura, "extract",
        lambda *a, **k: "We've detected that JavaScript is disabled in this browser. Please enable JavaScript.",
    )
    monkeypatch.setattr(ing, "_fetch_via_proxy", lambda url, ua: None)
    with pytest.raises(ValueError, match="JavaScript"):
        ing._ingest_web("https://example.com/spa-page")


def test_x_host_not_falsely_matched():
    """'x.com' substring must not match unrelated hosts like netflix.com."""
    from app.services.ingestion_service import _host, _X_HOSTS
    assert _host("https://netflix.com/title/123") not in _X_HOSTS
    assert _host("https://x.com/foo/status/1") in _X_HOSTS
    assert _host("https://twitter.com/foo/status/1") in _X_HOSTS


ARTICLE = "<html><head><title>题目</title></head><body><article>" + "<p>这是正文的一段话，讲了一件事情。</p>" * 30 + "</article></body></html>"


@pytest.fixture
def site(monkeypatch):
    """A real local web server. {path: (content type, body)}; counts the bytes it sent."""
    import http.server
    import threading

    import app.services.ingestion_service as ing

    pages, sent = {}, []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?")[0].replace("http://" + self.headers["Host"], "")
            kind, body = pages[path]
            self.send_response(200)
            if kind:
                self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            total = 0
            try:
                for i in range(0, len(body), 65536):
                    self.wfile.write(body[i:i + 65536])
                    total += len(body[i:i + 65536])
            except OSError:
                pass
            sent.append(total)

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(ing, "_webshare_proxy_url", lambda: base)  # it answers proxy requests too
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield base, pages, sent
    server.shutdown()


def test_a_page_in_an_old_chinese_encoding_is_readable(site):
    import trafilatura
    from app.services import ingestion_service as ing

    base, pages, _ = site
    pages["/a"] = ("text/html", ARTICLE.encode("gb18030"))
    title, text = ing.ingest("web", f"{base}/a")
    assert title == "题目" and "这是正文的一段话" in text
    assert "这是正文" in trafilatura.extract(ing._fetch_via_proxy(f"{base}/a", "ua"))


@pytest.mark.parametrize(("kind", "body"), [
    ("audio/mpeg", b"ID3" + bytes(30_000_000)),
    ("application/pdf", b"%PDF-1.7 " + b"x" * 3_000_000),
    (None, b"\0\1" * 1_000_000),
    ("text/html", b"<p>" + b"x" * 30_000_000),
])
def test_a_file_is_not_read_as_a_page(site, kind, body):
    """A long mp3 link used to be pulled whole through the paid proxy into memory."""
    from app.services import ingestion_service as ing

    base, pages, sent = site
    pages["/f"] = (kind, body)
    with pytest.raises(ValueError, match="链接是文件"):
        ing.ingest("web", f"{base}/f")
    with pytest.raises(ValueError, match="链接是文件"):
        ing._fetch_via_proxy(f"{base}/f", "ua")
    assert sent[-1] < 25_000_000


@pytest.mark.parametrize(("kind", "body"), [
    ("text/html; charset=gbk", ARTICLE.encode("gbk").replace("题目".encode("gbk"), "题目".encode("gbk") + b"\x80", 1)),
    ("text/html", ARTICLE.replace("<head>", '<head><meta charset="gb2312">').encode("gbk")[:-40] + b"\xb5</p></article></body></html>"),
    ("text/html", ARTICLE.encode("utf-16")),
    ("text/html", __import__("gzip").compress(ARTICLE.encode())),
    ("application/octet-stream", ARTICLE.encode()),
])
def test_odd_pages_are_still_read(site, kind, body):
    from app.services import ingestion_service as ing

    base, pages, _ = site
    pages["/a"] = (kind, body)
    assert "这是正文的一段话" in ing.ingest("web", f"{base}/a")[1]


def test_an_answer_meant_for_data_centres_still_leads_to_the_proxy(monkeypatch):
    from app.services import ingestion_service as ing

    def refused(url):
        raise ing.NotAPage()

    monkeypatch.setattr(ing, "_fetch_direct", refused)
    monkeypatch.setattr(ing, "_fetch_via_proxy", lambda url, ua: ARTICLE)
    assert "这是正文" in ing.ingest("web", "https://example.com/a")[1]
    monkeypatch.setattr(ing, "_fetch_via_proxy", lambda url, ua: None)
    with pytest.raises(ValueError, match="链接是文件"):
        ing.ingest("web", "https://example.com/a")


def test_garbled_text_is_not_summarised(monkeypatch):
    from app.services import ingestion_service as ing

    monkeypatch.setattr(ing, "_fetch_direct", lambda url: ARTICLE.replace("正文", "\ufffd\ufffd"))
    with pytest.raises(ValueError, match="没能从这个网页"):
        ing.ingest("web", "https://example.com/a")
