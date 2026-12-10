# Reference benchmark runs

These CSV files are the runs behind the tables and figures in
[`../BENCHMARKS.md`](../BENCHMARKS.md). They are committed so results can be
inspected without rerunning the harness.

| File | Contents |
|---|---|
| `results.csv` | 10 payloads x 12 degradation levels; stock, upscale and qr_revive outcomes plus latency |
| `ecc.csv` | ECC L/M/Q/H at two degradation levels |
| `ablation.csv` | stock / upscale / full / reconstruction-only at three levels |

Environment: CPython 3.14, CPU-only. Timings are indicative; the recovery
outcomes are deterministic for a given seed.

## Columns

`results.csv`

- `ppm` — pixels per module at the final resolution.
- `sigma_mod` — Gaussian blur sigma in module widths.
- `version`, `modules` — QR version and module count of the rendered symbol.
- `stock_ok`, `upscale_ok`, `ours_ok` — exact payload match.
- `ours_stage` — where qr_revive succeeded (`stock-decoder`, `format`, `flip-*`).
- `seed_source` — geometry candidate source (`cv2`, `aruco`, `radial`).
- `seconds`, `attempts`, `text` — latency, candidate count, returned payload.

`ecc.csv` adds `ecc` (L/M/Q/H). `ablation.csv` replaces the method flags with
`full_ok` and `recon_ok` (fast path disabled) and records both latencies.

Each case runs in a child process with a hard timeout (`benchmarks/execute.py`);
a pathological native decoder call is recorded as `timeout` and counted as a
failure rather than stalling the run.

## Regenerate

```bash
python -m benchmarks.run --per-payload 1 --max-seconds 8 --levels "..."
python -m benchmarks.ecc_sweep --levels "2.0:0.5,1.7:0.5"
python -m benchmarks.ablation --levels "2.4:0.4,2.0:0.5,1.7:0.5"
cp benchmarks/out/results.csv docs/benchmarks/results.csv
cp benchmarks/out/ecc.csv docs/benchmarks/ecc.csv
cp benchmarks/out/ablation.csv docs/benchmarks/ablation.csv
python scripts/plot_benchmarks.py
```
