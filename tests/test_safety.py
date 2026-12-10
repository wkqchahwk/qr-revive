import numpy as np
import pytest

from qr_revive import safety
from qr_revive.pipeline import load_gray
from qr_revive.safety import safe_url, sanitize_filename, sanitize_text, url_host


def test_safe_url_accepts_plain_http():
    assert safe_url("https://example.com/a?b=1#c") == "https://example.com/a?b=1#c"
    assert safe_url("http://example.com") == "http://example.com"
    assert safe_url("  https://example.com  ") == "https://example.com"


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "file:///etc/passwd",
        "ftp://example.com/x",
        "data:text/html,<script>1</script>",
        "https://user:pass@example.com/",
        "https://example.com/\x1b]0;pwn\x07",
        "https://example.com/a b",
        "https://example.com\\@evil.com",
        "https://localhost",
        "http://127.0.0.1/",
        "http://192.168.0.1/",
        "http://169.254.169.254/latest/meta-data",
        "https://",
        "",
        None,
    ],
)
def test_safe_url_rejects_dangerous(url):
    assert safe_url(url) is None


def test_safe_url_allowlist():
    allow = ["pixpixlink.com"]
    assert safe_url("https://t.pixpixlink.com/g4?d=1", allow)
    assert safe_url("https://pixpixlink.com/x", allow)
    assert safe_url("https://evilpixpixlink.com/x", allow) is None
    assert safe_url("https://pixpixlink.com.evil.com/x", allow) is None
    assert url_host("https://t.pixpixlink.com/g4") == "t.pixpixlink.com"


def test_sanitize_text_blocks_terminal_escapes():
    out = sanitize_text("\x1b]0;pwn\x07\nhello\rworld")
    assert "\x1b" not in out and "\x07" not in out
    assert "\n" not in out and "\r" not in out
    assert "\\x1b" in out and "\\x07" in out


def test_sanitize_filename():
    assert sanitize_filename("../../etc/passwd") == "etc_passwd"
    assert sanitize_filename("CON") == "_CON"
    assert sanitize_filename("a:b*c?") == "a_b_c"
    assert sanitize_filename("") == "image"
    assert len(sanitize_filename("x" * 500)) == 80


def test_pixel_limit(monkeypatch):
    monkeypatch.setattr(safety, "MAX_PIXELS", 100)
    assert safety.pixels_too_many(np.zeros((11, 11), np.uint8))
    with pytest.raises(ValueError):
        load_gray(np.zeros((11, 11), np.uint8))
    assert not safety.pixels_too_many(np.zeros((10, 10), np.uint8))
