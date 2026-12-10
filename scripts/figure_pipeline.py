"""Render a qualitative pipeline figure.

Shows the intermediate representations of one recovered candidate:
input -> rectified grid -> restored -> module matrix -> rebuilt symbol.

Usage: python scripts/figure_pipeline.py
Output: docs/assets/pipeline-stages.png
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.synthetic import degrade, render  # noqa: E402

from qr_revive.pipeline import clean_render, recover  # noqa: E402
from qr_revive.qrmatrix import render_matrix  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/assets/pipeline-stages.png"
TMP = ROOT / "build/figure"
CELL, PAD = 236, 16
CASES = ((2.0, 0.50, 1), (1.8, 0.45, 3), (2.4, 0.40, 0))


def font(size: int = 14, bold: bool = False):
    names = [
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def fit(img: np.ndarray, nearest: bool = False) -> Image.Image:
    if img.ndim == 2:
        pil = Image.fromarray(img, mode="L")
    else:
        pil = Image.fromarray(img)
    pil = pil.convert("RGB")
    factor = min(CELL / pil.width, CELL / pil.height)
    pil = pil.resize(
        (max(1, int(pil.width * factor)), max(1, int(pil.height * factor))),
        Image.NEAREST if nearest else Image.LANCZOS,
    )
    tile = Image.new("RGB", (CELL, CELL), "#1b1e26")
    tile.paste(pil, ((CELL - pil.width) // 2, (CELL - pil.height) // 2))
    return tile


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    chosen = None
    for ppm, sigma, payload_index in CASES:
        url = "https://youtu.be/dQw4w9WgXcQ"
        base, modules, version = render(url)
        degraded = degrade(base, ppm, sigma, seed=payload_index)
        result = recover(degraded, max_seconds=25, quick=False)
        if (
            result.ok
            and result.debug.get("canonical") is not None
            and result.debug.get("restored") is not None
            and result.debug.get("bits") is not None
        ):
            chosen = (ppm, sigma, url, version, modules, degraded, result)
            break
    if chosen is None:
        print("could not produce a recovered candidate for the figure", file=sys.stderr)
        return 1

    ppm, sigma, url, version, modules, degraded, result = chosen
    canonical = result.debug["canonical"]
    restored = result.debug["restored"]
    bits = result.debug["bits"]
    if restored.dtype != np.uint8:
        restored = (np.clip(restored, 0, 1) * 255).astype(np.uint8)

    clean_path = TMP / "clean.png"
    clean_render(result.text, str(clean_path), box=8)
    clean = np.array(Image.open(clean_path).convert("L"))

    tiles = [
        ("input (degraded)", fit(degraded, nearest=True)),
        ("rectified grid", fit(canonical)),
        ("restored", fit(restored)),
        ("module matrix", fit(render_matrix(bits, scale=8))),
        ("rebuilt symbol", fit(clean)),
    ]

    width = PAD * (len(tiles) + 1) + CELL * len(tiles)
    height = 46 + CELL + 28 + 46
    sheet = Image.new("RGB", (width, height), "#12141a")
    draw = ImageDraw.Draw(sheet)
    draw.text(
        (PAD, 14),
        f"qr_revive pipeline  |  {ppm:g} px/module, blur sigma {sigma:g} modules",
        fill="#e8eaf0",
        font=font(16, bold=True),
    )
    for index, (label, tile) in enumerate(tiles):
        x = PAD + index * (CELL + PAD)
        sheet.paste(tile, (x, 46))
        draw.text((x + 4, 46 + CELL + 7), label, fill="#9aa3b2", font=font(12))
    draw.text(
        (PAD, 46 + CELL + 30),
        f"{result.text}   (v{version}, {modules} modules, ECC {result.ecc}, "
        f"{result.stage}, {result.elapsed:.2f}s)",
        fill="#cfd4e0",
        font=font(12),
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
