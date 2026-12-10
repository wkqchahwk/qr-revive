"""Fail when tracked content contains secrets, local paths or private files.

This is deliberately conservative: it looks for high-confidence patterns only,
so normal documentation and URL fixtures are not flagged. It runs in pre-commit
and CI; `private/` is the sanctioned place for local-only material.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ALLOW_FILES = {
    "scripts/check_repo_hygiene.py",  # contains the patterns themselves
    "tests/test_hygiene.py",  # constructs fake patterns
}
TEXT_EXTENSIONS = {
    ".py",
    ".md",
    ".txt",
    ".toml",
    ".yml",
    ".yaml",
    ".json",
    ".csv",
    ".bat",
    ".cff",
    ".cfg",
    ".ini",
    ".html",
}
PRIVATE_DIRS = {"private", "secrets", "local"}
SENSITIVE_NAMES = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
SENSITIVE_SUFFIXES = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".kdbx",
    ".env",
    ".log",
    ".db",
    ".sqlite",
    ".sqlite3",
}
SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "build",
    "dist",
    "node_modules",
    ".venv",
    "benchmarks/out",
}

PATTERNS = (
    ("private key", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |PGP )?PRIVATE KEY-----")),
    ("github token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("github fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("openai-style key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("korean resident number", re.compile(r"\b\d{6}-?[1-4]\d{6}\b")),
    ("mobile phone number", re.compile(r"\b01[016789]-?\d{3,4}-?\d{4}\b")),
    ("windows user path", re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+", re.IGNORECASE)),
    ("macOS user path", re.compile(r"/Users/[^/\s]+/")),
    ("linux user path", re.compile(r"/home/[^/\s]+/")),
)


def tracked_files() -> list[Path]:
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        names = proc.stdout.decode("utf-8", "replace").split("\0")
        return [ROOT / name for name in names if name]
    except (OSError, subprocess.CalledProcessError):
        return [
            p
            for p in ROOT.rglob("*")
            if p.is_file() and not any(part in SKIP_DIRS for part in p.parts)
        ]


def scan_text(text: str) -> list[tuple[int, str, str]]:
    issues: list[tuple[int, str, str]] = []
    for label, pattern in PATTERNS:
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            issues.append((line, label, match.group(0)[:80]))
    return issues


def sensitive_reason(rel: str) -> str | None:
    parts = rel.lower().split("/")
    if any(part in PRIVATE_DIRS for part in parts[:-1]):
        return "private directory"
    name = parts[-1]
    if name == ".env.example":
        return None
    if name in SENSITIVE_NAMES or name.startswith(".env"):
        return "environment file"
    if Path(name).suffix.lower() in SENSITIVE_SUFFIXES:
        return "secret-like file"
    return None


def main() -> int:
    issues = 0
    files = tracked_files()
    for path in files:
        try:
            rel = path.relative_to(ROOT).as_posix()
        except ValueError:
            continue
        if rel in ALLOW_FILES:
            continue
        reason = sensitive_reason(rel)
        if reason:
            print(f"{rel}: {reason} must not be tracked")
            issues += 1
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line, label, snippet in scan_text(text):
            print(f"{rel}:{line}: {label}: {snippet}")
            issues += 1

    if issues:
        print(
            f"\nrepository hygiene: {issues} issue(s). "
            "Move private material to the git-ignored private/ directory.",
            file=sys.stderr,
        )
        return 1
    print(f"repository hygiene: ok ({len(files)} tracked files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
