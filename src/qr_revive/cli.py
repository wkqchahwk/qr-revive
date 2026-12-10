"""CLI: python -m qr_revive photo.jpg [--open] [--debug out/] [--json]

Also supports:
  --clipboard          recover the image currently on the clipboard
  --watch DIR          watch a folder and process images as they appear
  --open               open the recovered http(s) URL in the default browser
  --allow-domain D     with --open, only open URLs on D (repeatable)

QR payloads are untrusted: URLs are validated, terminal output is escaped, and
image size is bounded before decoding.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import webbrowser

from .clipboard import IMAGE_EXTS, grab_clipboard
from .pipeline import clean_render, load_gray, recover
from .safety import safe_url, sanitize_filename, sanitize_text, url_host


def open_url(text: str | None, allow_domains: list[str] | None = None) -> bool:
    """Open a URL only after strict validation (http(s), no credentials, no controls)."""
    url = safe_url(text, allow_domains)
    if not url:
        return False
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def _expand(patterns: list[str]) -> list[pathlib.Path]:
    files: list[pathlib.Path] = []
    for pat in patterns:
        p = pathlib.Path(pat)
        try:
            if p.is_dir():
                files += sorted(
                    q
                    for q in p.iterdir()
                    if q.is_file() and not q.is_symlink() and q.suffix.lower() in IMAGE_EXTS
                )
            elif any(ch in pat for ch in "*?["):
                files += sorted(
                    q
                    for q in pathlib.Path().glob(pat)
                    if q.is_file() and q.suffix.lower() in IMAGE_EXTS
                )
            elif p.is_file():
                files.append(p)
        except (OSError, ValueError, NotImplementedError):
            continue
    return files


def _write_debug(path: pathlib.Path, res, stem: str) -> dict:
    from .imageio import imwrite
    from .qrmatrix import render_matrix

    d = pathlib.Path(path)
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        return {}
    out = {}
    if res.debug.get("canonical") is not None:
        p = d / f"{stem}_canonical.png"
        imwrite(p, res.debug["canonical"])
        out["canonical"] = str(p)
    if res.debug.get("restored") is not None:
        import numpy as np

        r = res.debug["restored"]
        r = (np.clip(r, 0, 1) * 255).astype("uint8") if r.dtype != np.uint8 else r
        p = d / f"{stem}_restored.png"
        imwrite(p, r)
        out["restored"] = str(p)
    if res.debug.get("bits") is not None:
        p = d / f"{stem}_matrix.png"
        imwrite(p, render_matrix(res.debug["bits"], scale=6))
        out["matrix"] = str(p)
    return out


def _result_item(name: str, res) -> dict:
    return {
        "file": name,
        "ok": res.ok,
        "text": res.text,
        "stage": res.stage,
        "version": res.version,
        "modules": res.modules,
        "ecc": res.ecc,
        "source": res.seed_source,
        "elapsed_s": round(res.elapsed, 2),
        "attempts": res.attempts,
        "notes": res.notes,
        "debug": {},
        "opened": False,
    }


def process_image(f: pathlib.Path, args, do_open: bool = True) -> dict:
    try:
        gray = load_gray(f)
    except Exception as e:
        return {"file": str(f), "ok": False, "error": str(e)}
    res = recover(gray, max_seconds=args.max_seconds, quick=not args.no_quick)

    item = _result_item(str(f), res)
    stem = sanitize_filename(f.stem)
    if args.debug:
        item["debug"] = _write_debug(args.debug, res, stem)
    if args.clean_out and res.ok:
        d = pathlib.Path(args.clean_out)
        try:
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{stem}_clean.png"
            if clean_render(res.text, str(p)):
                item["clean"] = str(p)
        except OSError:
            pass
    if res.ok and do_open and args.open:
        item["opened"] = open_url(res.text, args.allow_domain)
    return item


def process_clipboard(args) -> dict:
    gray = grab_clipboard()
    if gray is None:
        return {
            "file": "<clipboard>",
            "ok": False,
            "error": "No image on the clipboard. Copy a screenshot and try again.",
        }
    res = recover(gray, max_seconds=args.max_seconds, quick=not args.no_quick)
    item = _result_item("<clipboard>", res)
    if args.debug and res.debug:
        item["debug"] = _write_debug(args.debug, res, "clipboard")
    if res.ok and args.open:
        item["opened"] = open_url(res.text, args.allow_domain)
    return item


def emit(item: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(item, ensure_ascii=False, flush=True))
        return
    name = sanitize_text(item.get("file"), 512)
    if item.get("ok"):
        text = sanitize_text(item.get("text"))
        print(f"{name}\n  -> {text}")
        extra = ""
        if item.get("opened"):
            extra = f"  [opened in browser: {url_host(item.get('text'))}]"
        print(
            f"  ({item.get('stage')}, v{item.get('version')} {item.get('modules')} modules, "
            f"{item.get('elapsed_s')}s, {item.get('attempts')} matrix attempts){extra}"
        )
    elif item.get("error"):
        print(f"{name}\n  !! {sanitize_text(item.get('error'), 512)}")
    else:
        print(
            f"{name}\n  !! not recovered "
            f"({item.get('elapsed_s')}s, {item.get('attempts')} attempts)"
        )


def watch_loop(directory: pathlib.Path, args) -> int:
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"[watch] cannot use {directory}: {sanitize_text(e, 200)}", file=sys.stderr)
        return 2
    if not directory.is_dir():
        print(f"[watch] not a directory: {sanitize_text(directory, 512)}", file=sys.stderr)
        return 2
    print(
        f"[watch] {sanitize_text(directory, 512)} - watching for new images"
        f"{' (links open automatically)' if args.open else ''}; Ctrl+C to stop",
        flush=True,
    )
    seen: set[tuple] = set()
    opened_urls: set[str] = set()
    last_open = 0.0

    def key_of(f: pathlib.Path):
        try:
            st = f.stat()
            return (str(f), st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def list_images():
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            return []
        return [
            f
            for f in entries
            if f.is_file() and not f.is_symlink() and f.suffix.lower() in IMAGE_EXTS
        ]

    # do not replay files that were already there when the watcher started
    for f in list_images():
        k = key_of(f)
        if k:
            seen.add(k)

    try:
        while True:
            for f in list_images():
                k = key_of(f)
                if k is None or k in seen:
                    continue
                seen.add(k)
                # give the writing application a moment to finish
                time.sleep(0.2)
                item = process_image(f, args, do_open=False)
                if item.get("ok") and args.open:
                    url = safe_url(item.get("text"), args.allow_domain)
                    now = time.time()
                    if url and url not in opened_urls and now - last_open >= 1.5:
                        if open_url(url):
                            opened_urls.add(url)
                            last_open = now
                            item["opened"] = True
                emit(item, args.json)
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n[watch] stopped", flush=True)
        return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="qr_revive",
        description="Recover QR code payloads from blurry, smeared or tiny photos.",
    )
    ap.add_argument("images", nargs="*", help="image file(s), a folder, or a glob")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--debug", metavar="DIR", help="write debug artifacts here")
    ap.add_argument("--max-seconds", type=float, default=15.0)
    ap.add_argument("--no-quick", action="store_true", help="skip the stock decoder fast path")
    ap.add_argument(
        "--clean-out", metavar="DIR", help="write a clean, re-generated QR PNG for each success"
    )
    ap.add_argument(
        "--open",
        action="store_true",
        help="open the recovered http(s) link (QR links are untrusted)",
    )
    ap.add_argument(
        "--allow-domain",
        metavar="DOMAIN",
        action="append",
        help="with --open, only open this domain and its subdomains (repeatable)",
    )
    ap.add_argument(
        "--clipboard", action="store_true", help="recover the image currently on the clipboard"
    )
    ap.add_argument(
        "--watch", metavar="DIR", help="watch a folder and process images as they appear"
    )
    args = ap.parse_args(argv)

    if not args.images and not args.clipboard and not args.watch:
        ap.error("provide an image path, or use --clipboard / --watch DIR")
    if not (0 < args.max_seconds <= 300):
        ap.error("--max-seconds must be between 0 and 300")

    if args.watch:
        return watch_loop(pathlib.Path(args.watch), args)

    results = []
    if args.clipboard:
        results.append(process_clipboard(args))

    files = _expand(args.images)
    if args.images and not files:
        print("No matching image files found.", file=sys.stderr)
    for f in files:
        results.append(process_image(f, args))

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for it in results:
            emit(it, False)

    return 0 if results and all(it.get("ok") for it in results) else 2


if __name__ == "__main__":
    sys.exit(main())
