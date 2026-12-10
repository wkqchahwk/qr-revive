"""Generate benchmark figures from the reference CSV files.

Inputs (committed):
    docs/benchmarks/results.csv
    docs/benchmarks/ecc.csv
    docs/benchmarks/ablation.csv

Outputs:
    docs/assets/benchmark-recovery.png/.svg
    docs/assets/benchmark-latency.png
    docs/assets/benchmark-ecc.png
    docs/assets/benchmark-ablation.png
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

METHODS = (
    ("stock_ok", "stock zxing", "#8a94a6", "o", "--"),
    ("upscale_ok", "upscale + unsharp", "#d99a2b", "s", "-."),
    ("ours_ok", "qr_revive", "#2f6fed", "^", "-"),
)


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def truth(value: str) -> bool:
    return str(value).lower() in ("1", "true", "yes")


def style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "savefig.dpi": 220,
            "font.size": 9,
            "axes.titlesize": 10,
            "axes.labelsize": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.22,
            "grid.linestyle": "-",
            "legend.frameon": False,
            "svg.fonttype": "none",
        }
    )


def plot_recovery(rows: list[dict], out: Path) -> None:
    by_key: dict[tuple[float, float], dict[str, int]] = defaultdict(
        lambda: {"n": 0, "stock_ok": 0, "upscale_ok": 0, "ours_ok": 0}
    )
    for row in rows:
        key = (float(row["ppm"]), float(row["sigma_mod"]))
        for field in ("stock_ok", "upscale_ok", "ours_ok"):
            by_key[key][field] += int(truth(row[field]))
        by_key[key]["n"] += 1

    ppms = sorted({k[0] for k in by_key})
    sigmas = sorted({k[1] for k in by_key})
    cols = 2
    rows_n = (len(ppms) + 1) // 2
    fig, axes = plt.subplots(rows_n, cols, figsize=(7.2, 2.5 * rows_n), sharey=True, squeeze=False)
    for index, ppm in enumerate(ppms):
        ax = axes[index // cols][index % cols]
        for field, label, color, marker, linestyle in METHODS:
            xs, ys = [], []
            for sigma in sigmas:
                cell = by_key.get((ppm, sigma))
                if not cell:
                    continue
                xs.append(sigma)
                ys.append(cell[field] / cell["n"])
            ax.plot(
                xs,
                ys,
                color=color,
                marker=marker,
                linestyle=linestyle,
                linewidth=1.5,
                markersize=4,
                label=label,
            )
        ax.set_title(f"{ppm:g} px/module")
        ax.set_ylim(-0.04, 1.04)
        ax.set_yticks([0, 0.5, 1.0])
        ax.set_xlabel("blur sigma (modules)")
        if index % cols == 0:
            ax.set_ylabel("exact recovery")
    for index in range(len(ppms), rows_n * cols):
        axes[index // cols][index % cols].set_visible(False)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    for suffix in ("png", "svg"):
        fig.savefig(out / f"benchmark-recovery.{suffix}", bbox_inches="tight")
    plt.close(fig)


def plot_latency(rows: list[dict], out: Path) -> None:
    times = np.sort(np.array([float(r["seconds"]) for r in rows]))
    if len(times) == 0:
        return
    cdf = np.arange(1, len(times) + 1) / len(times)
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    ax.plot(times, cdf, color="#2f6fed", linewidth=1.8)
    median = float(np.median(times))
    p95 = float(np.percentile(times, 95))
    for value, label in ((median, f"median {median:.2f}s"), (p95, f"p95 {p95:.2f}s")):
        ax.axvline(value, color="#8a94a6", linestyle=":", linewidth=1)
        ax.annotate(
            label, (value, 0.06), rotation=90, fontsize=8, color="#5b6474", ha="right", va="bottom"
        )
    ax.set_xlabel("wall clock (s)")
    ax.set_ylabel("fraction of cases")
    ax.set_ylim(0, 1.02)
    ax.set_title("Latency of accepted and rejected candidates")
    fig.tight_layout()
    fig.savefig(out / "benchmark-latency.png", bbox_inches="tight")
    plt.close(fig)


def plot_ecc(rows: list[dict], out: Path) -> None:
    levels = sorted({(float(r["ppm"]), float(r["sigma_mod"])) for r in rows})
    order = ["L", "M", "Q", "H"]
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    palette = ["#c23b3b", "#d99a2b", "#2f8f4e", "#2f6fed"]
    for color, (ppm, sigma) in zip(palette, levels, strict=False):
        xs, ys = [], []
        for ecc in order:
            cell = [
                r
                for r in rows
                if float(r["ppm"]) == ppm and float(r["sigma_mod"]) == sigma and r["ecc"] == ecc
            ]
            if not cell:
                continue
            xs.append(ecc)
            ys.append(sum(truth(r["ours_ok"]) for r in cell) / len(cell))
        ax.plot(
            xs, ys, marker="o", color=color, linewidth=1.5, label=f"{ppm:g} px, sigma {sigma:g}"
        )
    ax.set_ylim(-0.04, 1.04)
    ax.set_yticks([0, 0.5, 1.0])
    ax.set_xlabel("error-correction level")
    ax.set_ylabel("exact recovery")
    ax.set_title("Capacity / robustness trade-off")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "benchmark-ecc.png", bbox_inches="tight")
    plt.close(fig)


def plot_ablation(rows: list[dict], out: Path) -> None:
    levels = sorted({(float(r["ppm"]), float(r["sigma_mod"])) for r in rows})
    fields = (
        ("stock_ok", "stock", "#8a94a6"),
        ("upscale_ok", "upscale", "#d99a2b"),
        ("recon_ok", "recon only", "#7a5af8"),
        ("full_ok", "full", "#2f6fed"),
    )
    width = 0.18
    x = np.arange(len(levels))
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    for offset, (field, label, color) in enumerate(fields):
        values = []
        for ppm, sigma in levels:
            cell = [r for r in rows if float(r["ppm"]) == ppm and float(r["sigma_mod"]) == sigma]
            values.append(sum(truth(r[field]) for r in cell) / max(len(cell), 1))
        ax.bar(x + (offset - 1.5) * width, values, width, label=label, color=color)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{ppm:g}px / {sigma:g}" for ppm, sigma in levels], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("exact recovery")
    ax.set_title("Component ablation")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        ncol=4,
        bbox_to_anchor=(0.5, 1.0),
        frameon=False,
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(out / "benchmark-ablation.png", bbox_inches="tight")
    plt.close(fig)


def main(argv=None) -> int:
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, default=root / "docs/benchmarks/results.csv")
    ap.add_argument("--ecc", type=Path, default=root / "docs/benchmarks/ecc.csv")
    ap.add_argument("--ablation", type=Path, default=root / "docs/benchmarks/ablation.csv")
    ap.add_argument("--out", type=Path, default=root / "docs/assets")
    args = ap.parse_args(argv)

    if not args.results.exists():
        print(f"missing {args.results}; run the benchmark first")
        return 1
    style()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = read_rows(args.results)
    plot_recovery(rows, args.out)
    plot_latency(rows, args.out)
    if args.ecc.exists():
        plot_ecc(read_rows(args.ecc), args.out)
    if args.ablation.exists():
        plot_ablation(read_rows(args.ablation), args.out)
    print(f"wrote figures to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
