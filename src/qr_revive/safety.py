"""Input/output hardening.

QR payloads and image files are untrusted input. This module keeps:

* URLs handed to the OS browser constrained to plain http(s), no credentials,
  no control characters, optional domain allowlist;
* payload text safe to print in a terminal (no ANSI/OSC escape injection);
* filenames built from user input safe on Windows (no traversal, reserved names);
* image size / file size limits so a malicious file cannot exhaust memory.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from urllib.parse import urlsplit

MAX_URL_LEN = 2048
MAX_TEXT_LEN = 8192
MAX_PIXELS = 80_000_000  # 80 MP
MAX_FILE_BYTES = 64 * 1024 * 1024  # 64 MiB

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")
_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_text(text: object, limit: int = MAX_TEXT_LEN) -> str:
    """Escape control characters so a QR payload cannot inject terminal escapes."""
    if text is None:
        return ""
    s = str(text)
    if len(s) > limit:
        s = s[:limit] + "..."
    return _CONTROL.sub(lambda m: f"\\x{ord(m.group()):02x}", s)


def safe_url(text: str | None, allow_domains: list[str] | tuple[str, ...] | None = None):
    """Return a URL that is safe to hand to a browser, or None.

    Rejects non-http(s) schemes, whitespace/control characters, credentials in
    the authority, hosts without a dot, and (optionally) any host outside the
    allowlist. The allowlist matches the domain and its subdomains.
    """
    if not text:
        return None
    s = str(text).strip()
    if len(s) > MAX_URL_LEN:
        return None
    if _CONTROL.search(s) or any(ch.isspace() for ch in s) or "\\" in s:
        return None
    try:
        u = urlsplit(s)
    except ValueError:
        return None
    if u.scheme.lower() not in ("http", "https"):
        return None
    if not u.netloc or not u.hostname:
        return None
    if u.username is not None or u.password is not None:
        return None
    host = u.hostname.lower().rstrip(".")
    if "." not in host:
        return None
    # do not let a QR auto-open local/private services (router admin, metadata...)
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        if not ip.is_global:
            return None
    except ValueError:
        pass
    if allow_domains:
        domains = [d.lower().strip(".") for d in allow_domains if d]
        if not any(host == d or host.endswith("." + d) for d in domains):
            return None
    return s


def url_host(text: str | None) -> str:
    """Host for display; IDNs are shown in punycode so homographs are visible."""
    try:
        host = (urlsplit(str(text)).hostname or "").lower()
    except ValueError:
        return ""
    try:
        return host.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        return host


def sanitize_filename(stem: str, limit: int = 80) -> str:
    """Make a stem safe for a Windows/Linux file name (no traversal, no ADS)."""
    s = _UNSAFE_FILENAME.sub("_", str(stem)).strip("._-")
    s = s[:limit] or "image"
    if s.upper() in _RESERVED:
        s = "_" + s
    return s


def file_too_large(path) -> bool:
    try:
        return Path(path).stat().st_size > MAX_FILE_BYTES
    except OSError:
        return True


def pixels_too_many(img) -> bool:
    return img is not None and img.shape[0] * img.shape[1] > MAX_PIXELS
