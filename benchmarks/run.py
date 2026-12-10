"""Reproduce the degradation benchmark.

Usage
-----
python -m benchmarks.run --per-payload 1 --max-seconds 8 \
    --levels "2.4:0.4,2.0:0.5,1.7:0.45"

Outputs ``benchmarks/out/results.json`` and ``results.csv`` plus the degraded
images, so a run is fully inspectable.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.execute import run_case  # noqa: E402
from benchmarks.synthetic import PAYLOADS, degrade, render  # noqa: E402
from qr_revive.imageio import imwrite  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def parse_levels(spec: str) -> list[tuple[float, float]]:
    levels: list[tuple[float, float]] = []
    for part in spec.split(","):
        if not part.strip():
            continue
        ppm, sigma = part.split(":")
        levels.append((float(ppm), float(sigma)))
    return levels


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--per-payload", type=int, default=1)
    ap.add_argument("--max-seconds", type=float, default=15.0)
    ap.add_argument(
        "--levels",
        default="2.4:0.4,2.0:0.5,1.7:0.45",
        help="comma-separated pixels-per-module:blur-sigma pairs",
    )
    args = ap.parse_args(argv)

    levels = parse_levels(args.levels)
    if not levels:
        ap.error("no levels given")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "images").mkdir(exist_ok=True)

    rows: list[dict] = []
    print(f"{'ppm':>5} {'sigma':>6} | {'stock':>10} | {'upscale':>10} | {'qr_revive':>10} | mean s")
    for ppm, sigma in levels:
        stock_ok = upscale_ok = ours_ok = total = 0
        times: list[float] = []
        for pi, url in enumerate(PAYLOADS):
            for rep in range(args.per_payload):
                base, modules, version = render(url)
                degraded = degrade(base, ppm, sigma, seed=pi * 100 + rep)
                imwrite(OUT / "images" / f"ppm{ppm}_sig{sigma}_{pi}_{rep}.png", degraded)

                case = run_case(degraded, url, args.max_seconds, quick=True)
                is_stock = case["stock_text"] == url
                is_upscale = case["upscale_text"] == url
                is_ours = case["ok"] and case["text"] == url
                elapsed = float(case["seconds"])

                total += 1
                stock_ok += is_stock
                upscale_ok += is_upscale
                ours_ok += is_ours
                times.append(elapsed)
                rows.append(
                    {
                        "ppm": ppm,
                        "sigma_mod": sigma,
                        "payload": pi,
                        "rep": rep,
                        "version": version,
                        "modules": modules,
                        "stock_ok": is_stock,
                        "upscale_ok": is_upscale,
                        "ours_ok": is_ours,
                        "ours_stage": case["stage"],
                        "seed_source": case["seed_source"],
                        "seconds": round(elapsed, 3),
                        "attempts": case["attempts"],
                        "text": case["text"],
                        "timeout": case["timeout"],
                    }
                )

        print(
            f"{ppm:>5} {sigma:>6} | {stock_ok:>4}/{total:<5} | "
            f"{upscale_ok:>4}/{total:<5} | "
            f"{ours_ok:>4}/{total:<5} | {np.mean(times):6.2f}"
        )

    (OUT / "results.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    with (OUT / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    total = len(rows)
    print(
        f"\noverall: stock {sum(r['stock_ok'] for r in rows)}/{total}  "
        f"upscale {sum(r['upscale_ok'] for r in rows)}/{total}  "
        f"qr_revive {sum(r['ours_ok'] for r in rows)}/{total}"
    )
    print(f"raw results: {OUT / 'results.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
