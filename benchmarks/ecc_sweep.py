"""Recovery rate by QR error-correction level.

Usage:
    python -m benchmarks.ecc_sweep --levels "2.0:0.5,1.7:0.5"

At a fixed degradation, ECC L/M/Q/H trade payload capacity for module-error
tolerance. The script keeps the payload set and degradation seeds fixed so the
only variable is the ECC level.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import qrcode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.execute import run_case  # noqa: E402
from benchmarks.synthetic import PAYLOADS, degrade, render  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
ECC = {
    "L": qrcode.constants.ERROR_CORRECT_L,
    "M": qrcode.constants.ERROR_CORRECT_M,
    "Q": qrcode.constants.ERROR_CORRECT_Q,
    "H": qrcode.constants.ERROR_CORRECT_H,
}


def parse_levels(spec: str) -> list[tuple[float, float]]:
    levels = []
    for part in spec.split(","):
        if part.strip():
            ppm, sigma = part.split(":")
            levels.append((float(ppm), float(sigma)))
    return levels


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--levels", default="2.0:0.5,1.7:0.5")
    ap.add_argument("--max-seconds", type=float, default=8.0)
    args = ap.parse_args(argv)

    levels = parse_levels(args.levels)
    OUT.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    print(
        f"{'ppm':>5} {'sigma':>6} | {'ecc':>3} | {'stock':>7} | {'upscale':>7} | {'qr_revive':>9}"
    )
    for ppm, sigma in levels:
        for ecc_name, ecc in ECC.items():
            stock_ok = upscale_ok = ours_ok = total = 0
            for pi, url in enumerate(PAYLOADS):
                base, modules, version = render(url, ecc=ecc)
                degraded = degrade(base, ppm, sigma, seed=pi * 100)
                case = run_case(degraded, url, args.max_seconds, quick=True)
                is_stock = case["stock_text"] == url
                is_upscale = case["upscale_text"] == url
                is_ours = case["ok"] and case["text"] == url
                total += 1
                stock_ok += is_stock
                upscale_ok += is_upscale
                ours_ok += is_ours
                rows.append(
                    {
                        "ppm": ppm,
                        "sigma_mod": sigma,
                        "ecc": ecc_name,
                        "payload": pi,
                        "version": version,
                        "modules": modules,
                        "stock_ok": is_stock,
                        "upscale_ok": is_upscale,
                        "ours_ok": is_ours,
                        "seconds": case["seconds"],
                        "timeout": case["timeout"],
                    }
                )
            print(
                f"{ppm:>5} {sigma:>6} | {ecc_name:>3} | {stock_ok:>3}/{total:<3} | "
                f"{upscale_ok:>3}/{total:<3} | {ours_ok:>4}/{total:<4}"
            )

    (OUT / "ecc.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    with (OUT / "ecc.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nraw results: {OUT / 'ecc.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
