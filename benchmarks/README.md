# Benchmarks

All harnesses use the same physically motivated degradation model
(`synthetic.py`): render at 20 px/module, Gaussian blur at that resolution,
area-downsample, rotate, add noise, JPEG-encode. `sigma_mod` is blur in module
widths, so severity is independent of output size.

| Script | Purpose | Reference output |
|---|---|---|
| `python -m benchmarks.run` | 12-level degradation grid: stock / upscale / qr_revive | `docs/benchmarks/results.csv` |
| `python -m benchmarks.ecc_sweep` | recovery by ECC level L/M/Q/H | `docs/benchmarks/ecc.csv` |
| `python -m benchmarks.ablation` | stock / upscale / full / reconstruction-only | `docs/benchmarks/ablation.csv` |

Raw runs are written to `benchmarks/out/` (git-ignored). The committed CSVs in
`docs/benchmarks/` are the reference runs used by the figures.
`execute.py` isolates each case in a child process with a hard timeout so a
native decoder stall cannot hang the harness.

## Reference commands

```bash
python -m benchmarks.run --per-payload 1 --max-seconds 8 \
  --levels "2.4:0.25,2.4:0.4,2.4:0.55,2.0:0.25,2.0:0.4,2.0:0.55,1.7:0.25,1.7:0.4,1.7:0.55,1.5:0.25,1.5:0.4,1.5:0.55"

python -m benchmarks.ecc_sweep --levels "2.0:0.5,1.7:0.5"

python -m benchmarks.ablation --levels "2.4:0.4,2.0:0.5,1.7:0.5"
```

Regenerate the figures with `python scripts/plot_benchmarks.py` and the
qualitative pipeline figure with `python scripts/figure_pipeline.py`.

The degradation model, metrics and statistical caveats are documented in
[`docs/METHODOLOGY.md`](../docs/METHODOLOGY.md). Measured results are in
[`docs/BENCHMARKS.md`](../docs/BENCHMARKS.md).
