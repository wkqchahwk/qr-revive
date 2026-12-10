"""Baseline and component ablation.

Compares, at the same degradation levels:

* ``stock``      - zxing on the raw image,
* ``upscale``    - Lanczos + unsharp retry,
* ``full``       - qr_revive including the stock fast path,
* ``recon_only`` - qr_revive with the fast path disabled.

The gap between ``full`` and ``recon_only`` shows what the fast path contributes
on easier images; the gap between ``upscale`` and ``recon_only`` shows what
grid reconstruction contributes over naive enhancement.

Usage:
    python -m benchmarks.ablation --levels "2.4:0.4,2.0:0.5,1.7:0.5"
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.execute import run_case  # noqa: E402
from benchmarks.synthetic import PAYLOADS, degrade, render  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def parse_levels(spec: str) -> list[tuple[float, float]]:
    levels = []
    for part in spec.split(","):
        if part.strip():
            ppm, sigma = part.split(":")
            levels.append((float(ppm), float(sigma)))
    return levels


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--levels", default="2.4:0.4,2.0:0.5,1.7:0.5")
    ap.add_argument("--max-seconds", type=float, default=8.0)
    args = ap.parse_args(argv)

    levels = parse_levels(args.levels)
    OUT.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    print(f"{'ppm':>5} {'sigma':>6} | {'stock':>7} | {'upscale':>7} | {'full':>7} | {'recon':>7}")
    for ppm, sigma in levels:
        counts = dict.fromkeys(("stock", "upscale", "full", "recon"), 0)
        total = 0
        for pi, url in enumerate(PAYLOADS):
            base, modules, version = render(url)
            degraded = degrade(base, ppm, sigma, seed=pi * 100)
            full = run_case(degraded, url, args.max_seconds, quick=True)
            recon = run_case(degraded, url, args.max_seconds, quick=False)

            is_stock = full["stock_text"] == url
            is_upscale = full["upscale_text"] == url
            is_full = full["ok"] and full["text"] == url
            is_recon = recon["ok"] and recon["text"] == url
            total += 1
            counts["stock"] += is_stock
            counts["upscale"] += is_upscale
            counts["full"] += is_full
            counts["recon"] += is_recon
            rows.append(
                {
                    "ppm": ppm,
                    "sigma_mod": sigma,
                    "payload": pi,
                    "version": version,
                    "modules": modules,
                    "stock_ok": is_stock,
                    "upscale_ok": is_upscale,
                    "full_ok": is_full,
                    "recon_ok": is_recon,
                    "full_seconds": full["seconds"],
                    "recon_seconds": recon["seconds"],
                    "timeout": full["timeout"] or recon["timeout"],
                }
            )
        print(
            f"{ppm:>5} {sigma:>6} | {counts['stock']:>3}/{total:<3} | "
            f"{counts['upscale']:>3}/{total:<3} | {counts['full']:>3}/{total:<3} | "
            f"{counts['recon']:>3}/{total:<3}"
        )

    (OUT / "ablation.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    with (OUT / "ablation.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nraw results: {OUT / 'ablation.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
