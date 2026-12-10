"""Turn the reference CSVs into Markdown tables.

Usage: python scripts/summarize_benchmarks.py
Output: docs/benchmarks/summary.md
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path


def truth(value: str) -> bool:
    return str(value).lower() in ("1", "true", "yes")


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main(argv=None) -> int:
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, default=root / "docs/benchmarks/results.csv")
    ap.add_argument("--ecc", type=Path, default=root / "docs/benchmarks/ecc.csv")
    ap.add_argument("--ablation", type=Path, default=root / "docs/benchmarks/ablation.csv")
    ap.add_argument("--out", type=Path, default=root / "docs/benchmarks/summary.md")
    args = ap.parse_args(argv)

    lines = ["# Generated benchmark summary", ""]
    if args.results.exists():
        rows = read(args.results)
        cells: dict[tuple[float, float], dict[str, float]] = defaultdict(
            lambda: {"n": 0, "stock": 0, "upscale": 0, "ours": 0, "t": 0.0}
        )
        for row in rows:
            key = (float(row["ppm"]), float(row["sigma_mod"]))
            cell = cells[key]
            cell["n"] += 1
            cell["stock"] += truth(row["stock_ok"])
            cell["upscale"] += truth(row["upscale_ok"])
            cell["ours"] += truth(row["ours_ok"])
            cell["t"] += float(row["seconds"])
        lines += [
            "## Degradation grid",
            "",
            "| px/module | blur sigma | stock | upscale | qr_revive | mean s |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
        for (ppm, sigma), cell in sorted(cells.items()):
            n = int(cell["n"])
            lines.append(
                f"| {ppm:g} | {sigma:g} | {int(cell['stock'])}/{n} | "
                f"{int(cell['upscale'])}/{n} | {int(cell['ours'])}/{n} | "
                f"{cell['t'] / n:.2f} |"
            )
        total = len(rows)
        lines.append(
            f"| **total** | | **{sum(truth(r['stock_ok']) for r in rows)}/{total}** | "
            f"**{sum(truth(r['upscale_ok']) for r in rows)}/{total}** | "
            f"**{sum(truth(r['ours_ok']) for r in rows)}/{total}** | |"
        )
        lines.append("")

    if args.ecc.exists():
        rows = read(args.ecc)
        lines += [
            "## Error-correction levels",
            "",
            "| px/module | blur sigma | ECC | stock | upscale | qr_revive |",
            "|---:|---:|:---:|---:|---:|---:|",
        ]
        groups: dict[tuple[float, float, str], list[dict]] = defaultdict(list)
        for row in rows:
            groups[(float(row["ppm"]), float(row["sigma_mod"]), row["ecc"])].append(row)
        ecc_order = {"L": 0, "M": 1, "Q": 2, "H": 3}
        for (ppm, sigma, ecc), group in sorted(
            groups.items(), key=lambda kv: (kv[0][0], kv[0][1], ecc_order.get(kv[0][2], 9))
        ):
            n = len(group)
            lines.append(
                f"| {ppm:g} | {sigma:g} | {ecc} | "
                f"{sum(truth(r['stock_ok']) for r in group)}/{n} | "
                f"{sum(truth(r['upscale_ok']) for r in group)}/{n} | "
                f"{sum(truth(r['ours_ok']) for r in group)}/{n} |"
            )
        lines.append("")

    if args.ablation.exists():
        rows = read(args.ablation)
        lines += [
            "## Component ablation",
            "",
            "| px/module | blur sigma | stock | upscale | full | reconstruction only |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
        groups: dict[tuple[float, float], list[dict]] = defaultdict(list)
        for row in rows:
            groups[(float(row["ppm"]), float(row["sigma_mod"]))].append(row)
        for (ppm, sigma), group in sorted(groups.items()):
            n = len(group)
            lines.append(
                f"| {ppm:g} | {sigma:g} | "
                f"{sum(truth(r['stock_ok']) for r in group)}/{n} | "
                f"{sum(truth(r['upscale_ok']) for r in group)}/{n} | "
                f"{sum(truth(r['full_ok']) for r in group)}/{n} | "
                f"{sum(truth(r['recon_ok']) for r in group)}/{n} |"
            )
        lines.append("")

    lines += [
        "Generated from the committed CSVs in this directory by",
        "`scripts/summarize_benchmarks.py`. See `../BENCHMARKS.md` for interpretation.",
        "",
    ]
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
