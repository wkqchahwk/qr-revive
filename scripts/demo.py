"""Render a before/after sheet for a few synthetic degradation levels.

Usage: python scripts/demo.py
Output: build/demo/montage.png (not committed).
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.synthetic import PAYLOADS, degrade, render, stock_decode  # noqa: E402

from qr_revive.imageio import imwrite  # noqa: E402
from qr_revive.pipeline import clean_render, recover  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "build" / "demo"
CASES = (
    ("mild", 2.6, 0.25, 0),
    ("moderate", 2.1, 0.40, 1),
    ("hard", 1.8, 0.45, 3),
    ("very hard", 1.5, 0.55, 4),
)
CELL, PAD, TEXT_H = 240, 18, 62


def font(size: int = 16, bold: bool = False):
    names = [
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf",
    ]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def fit(img: np.ndarray, size: int = CELL, nearest: bool = False) -> Image.Image:
    if img.ndim == 2:
        pil = Image.fromarray(img, mode="L")
    else:
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    pil = pil.convert("RGB")
    factor = min(size / pil.width, size / pil.height)
    pil = pil.resize(
        (max(1, int(pil.width * factor)), max(1, int(pil.height * factor))),
        Image.NEAREST if nearest else Image.LANCZOS,
    )
    tile = Image.new("RGB", (size, size), "#1b1e26")
    tile.paste(pil, ((size - pil.width) // 2, (size - pil.height) // 2))
    return tile


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for label, ppm, sigma, payload_index in CASES:
        url = PAYLOADS[payload_index]
        base, modules, version = render(url)
        degraded = degrade(base, ppm, sigma, seed=payload_index)
        imwrite(OUT / f"input_{label.replace(' ', '_')}.png", degraded)
        result = recover(degraded, max_seconds=15, quick=False)
        stock_ok = stock_decode(degraded) == url

        if result.debug.get("restored") is not None:
            restored = result.debug["restored"]
            if restored.dtype != np.uint8:
                restored = (np.clip(restored, 0, 1) * 255).astype(np.uint8)
            restored_tile = fit(restored)
        else:
            restored_tile = fit(np.full((10, 10), 30, np.uint8))

        if result.ok:
            clean_path = OUT / f"clean_{label.replace(' ', '_')}.png"
            clean_render(result.text, str(clean_path), box=8)
            clean_tile = fit(np.array(Image.open(clean_path).convert("L")))
        else:
            clean_tile = fit(np.full((10, 10), 30, np.uint8))

        rows.append(
            (
                label,
                version,
                modules,
                stock_ok,
                result,
                [fit(degraded, nearest=True), restored_tile, clean_tile],
            )
        )

    width = PAD * 4 + CELL * 3
    height = 54 + len(rows) * (CELL + TEXT_H + PAD)
    sheet = Image.new("RGB", (width, height), "#12141a")
    draw = ImageDraw.Draw(sheet)
    draw.text(
        (PAD, 16),
        "qr_revive  |  input  ->  restored canonical  ->  clean re-render",
        fill="#e8eaf0",
        font=font(19, bold=True),
    )
    for index, name in enumerate(("input", "restored", "clean QR")):
        draw.text((PAD + index * (CELL + PAD), 40), name, fill="#9aa3b2", font=font(12))

    y = 54
    for label, version, modules, stock_ok, result, cells in rows:
        for index, cell in enumerate(cells):
            sheet.paste(cell, (PAD + index * (CELL + PAD), y))
        status = "recovered" if result.ok else "failed"
        color = "#5ee08a" if result.ok else "#ff6b6b"
        draw.text(
            (PAD, y + CELL + 6),
            f"{label:10s}  v{version} ({modules} modules)  "
            f"stock {'ok' if stock_ok else 'fail'}  qr_revive {status}  {result.elapsed:.1f}s",
            fill=color,
            font=font(15, bold=True),
        )
        line = (
            f"-> {result.text}"
            if result.ok
            else "-> information limit (beyond Reed-Solomon capacity)"
        )
        draw.text((PAD, y + CELL + 28), line[:112], fill="#cfd4e0", font=font(14))
        y += CELL + TEXT_H + PAD

    path = OUT / "montage.png"
    sheet.save(path)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
