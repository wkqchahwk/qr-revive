# Benchmarks

![Recovery by degradation](assets/benchmark-recovery.png)

The harness renders a QR at 20 px/module, applies Gaussian blur **at that
resolution**, area-downsamples to the target pixels per module, rotates, adds
sensor noise and JPEG-encodes at quality 55. `sigma` is blur in module widths, so
severity does not depend on the output resolution.

Two baselines are reported next to `qr_revive`:

- **stock** — zxing-cpp on the raw image (inversion enabled; the detector
  handles arbitrary rotation).
- **upscale** — Lanczos 2-4x plus three unsharp-mask strengths, retried with
  zxing. This is the obvious first attempt at a blurry QR.

Ten payloads, twelve degradation levels, ECC M.

## Degradation grid

| px/module | blur sigma | stock | upscale | qr_revive | mean time |
|---:|---:|---:|---:|---:|---:|
| 2.4 | 0.25 | 10/10 | 10/10 | **10/10** | 0.00 s |
| 2.4 | 0.40 | 7/10 | 10/10 | **10/10** | 0.00 s |
| 2.4 | 0.55 | 0/10 | 1/10 | **10/10** | 1.77 s |
| 2.0 | 0.25 | 10/10 | 10/10 | **10/10** | 0.00 s |
| 2.0 | 0.40 | 0/10 | 10/10 | **10/10** | 0.00 s |
| 2.0 | 0.55 | 0/10 | 0/10 | **5/10** | 4.77 s |
| 1.7 | 0.25 | 4/10 | 10/10 | **10/10** | 0.00 s |
| 1.7 | 0.40 | 0/10 | 10/10 | **10/10** | 0.45 s |
| 1.7 | 0.55 | 0/10 | 0/10 | **2/10** | 5.71 s |
| 1.5 | 0.25 | 0/10 | 10/10 | **10/10** | 0.00 s |
| 1.5 | 0.40 | 0/10 | 3/10 | **8/10** | 2.93 s |
| 1.5 | 0.55 | 0/10 | 0/10 | 0/10 | 6.98 s |
| **total** | | **31/120** | **74/120** | **95/120** | |

Rows with 0.00 s are solved by the stock-decoder fast path (scaled retries).
All other successes come from grid reconstruction. The upscale baseline is
strong at moderate blur; grid reconstruction is what survives at 0.55 module
blur, where upscaling has nothing left to sharpen.

## Latency

![Latency CDF](assets/benchmark-latency.png)

Median 0.01 s, p95 7.69 s. Easier inputs exit immediately through the fast path;
failures spend the search budget. The library enforces a monotonic deadline, and
the harness isolates each case in a child process with a hard timeout, so a
pathological native decoder call cannot stall a run.

## Error-correction level

![Recovery by ECC level](assets/benchmark-ecc.png)

| px/module | blur sigma | ECC | stock | upscale | qr_revive |
|---:|---:|:---:|---:|---:|---:|
| 2.0 | 0.5 | L | 0/10 | 1/10 | **9/10** |
| 2.0 | 0.5 | M | 0/10 | 2/10 | **10/10** |
| 2.0 | 0.5 | Q | 0/10 | 5/10 | **10/10** |
| 2.0 | 0.5 | H | 0/10 | 9/10 | **10/10** |
| 1.7 | 0.5 | L | 0/10 | 0/10 | **5/10** |
| 1.7 | 0.5 | M | 0/10 | 0/10 | **6/10** |
| 1.7 | 0.5 | Q | 0/10 | 0/10 | **10/10** |
| 1.7 | 0.5 | H | 0/10 | 0/10 | **10/10** |

The trade-off is the expected one: level L stores more payload but tolerates
fewer module errors, so at 1.7 px/module and 0.5 sigma it recovers 5/10 while
Q/H recover 10/10. Symbols with a small payload and level H are the easiest
targets for an automatic pipeline.

## Component ablation

![Component ablation](assets/benchmark-ablation.png)

| px/module | blur sigma | stock | upscale | full | reconstruction only |
|---:|---:|---:|---:|---:|---:|
| 2.4 | 0.4 | 7/10 | 10/10 | **10/10** | 10/10 |
| 2.0 | 0.5 | 0/10 | 2/10 | **10/10** | 10/10 |
| 1.7 | 0.5 | 0/10 | 0/10 | **6/10** | 6/10 |

At these hard levels the fast path adds no successes; reconstruction drives
recovery. The fast path's contribution is latency on easy inputs (the 0.00 s
rows above) and coverage of inverted/polarity variants, not hard-case accuracy.

## Scene-level test

QR placed in a larger scene with perspective, an illumination gradient,
downscaling, blur and JPEG (about 230 px, v2-v4 symbols, sigma 0.3-0.4 modules):

| | stock zxing | qr_revive |
|---|---:|---:|
| 10 images | 2/10 | **10/10** |

## Interpretation

- The fast path handles mild blur; reconstruction dominates from about 0.4
  module blur at 2 px/module.
- At 1.5 px/module with 0.55 module blur, the symbol is at the information limit
  for level-M Reed-Solomon. Failures here are expected, and the tool reports
  them rather than guessing.
- Level L symbols need more module accuracy than the same image at Q/H; see the
  ECC table.
- Latency grows on failures because the search exhausts its candidate budget.
  The default budget is 15 s; `--max-seconds` bounds it.

## Reference data

Committed runs live in [`benchmarks/`](benchmarks/):

- [`results.csv`](benchmarks/results.csv) — the degradation grid.
- [`ecc.csv`](benchmarks/ecc.csv) — ECC sweep.
- [`ablation.csv`](benchmarks/ablation.csv) — component ablation.
- [`summary.md`](benchmarks/summary.md) — generated Markdown tables.

## Caveats

See [METHODOLOGY.md](METHODOLOGY.md) for the degradation model, the
oracle-geometry study and statistical caveats. Timings are from a desktop CPU
and are indicative only.

## Reproduce

```bash
python -m benchmarks.run --per-payload 1 --max-seconds 8 \
  --levels "2.4:0.25,2.4:0.4,2.4:0.55,2.0:0.25,2.0:0.4,2.0:0.55,1.7:0.25,1.7:0.4,1.7:0.55,1.5:0.25,1.5:0.4,1.5:0.55"
python -m benchmarks.ecc_sweep --levels "2.0:0.5,1.7:0.5"
python -m benchmarks.ablation --levels "2.4:0.4,2.0:0.5,1.7:0.5"
python scripts/plot_benchmarks.py
python scripts/summarize_benchmarks.py
python scripts/figure_pipeline.py
```
