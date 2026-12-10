# qr_revive

Recover QR payloads from blurry, low-resolution photographs.

[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![CI](https://github.com/wkqchahwk/qr-revive/actions/workflows/ci.yml/badge.svg)](https://github.com/wkqchahwk/qr-revive/actions/workflows/ci.yml)

`qr_revive` does not try to make a photograph look sharper. It reconstructs the
QR **module grid**, inverts the optical blur in module space, rebuilds a legal
symbol, and reports a payload only when zxing's Reed-Solomon checksum passes.
The result is an offline recovery pipeline that is useful exactly where stock
decoders fail: a few pixels per module, defocus, and JPEG compression.

**Result at a glance:** in a 120-case synthetic degradation sweep it recovers **95** cases where stock zxing-cpp manages **31** and a Lanczos-upscale retry manages **74**, at a median latency of **0.01 s** (p95 7.69 s). Every reported payload passed the Reed-Solomon checksum.

![recovery examples](docs/assets/montage.png)

## Why

A QR module photographed at two pixels wide is not an image-quality problem; it
is a sampling problem. Neighbouring modules are mixed by the lens, the timing
pattern stops being detectable, and the decoder gives up. Upscaling cannot
recover a lattice that was never sampled, and super-resolution networks
hallucinate module edges that break the error-correcting code.

The information is still there if the symbol is resampled onto its own grid:
rectify the projective distortion, estimate the point-spread function, solve for
the module values, restore the known function patterns, and let the checksum
decide.

## Features

- **Grid reconstruction** with sub-pixel finder/alignment refinement.
- **Blind-ish restoration**: Richardson-Lucy over a PSF sweep plus a
  module-space binary MAP solver.
- **Reed-Solomon verification**: no payload is emitted unless the symbol checksum
  passes.
- **Search with early exit**: geometry seeds, version hypotheses, restoration
  parameters, 32 `(ECC, mask)` combinations and uncertain-bit flips.
- **Offline and local**: no network calls, no telemetry.
- **CLI, Python API, GUI**, and Windows drag-and-drop/clipboard/watch launchers.
- **Hardened I/O**: URL allowlisting, terminal escape escaping, file/image
  limits, safe output names.

## Install

From source (the package is not yet published on PyPI):

```bash
git clone https://github.com/wkqchahwk/qr-revive.git
cd qr-revive
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
python -m pip install -e .
```

Requirements: Python 3.10+, NumPy, OpenCV (headless), Pillow, zxing-cpp and
qrcode. Tkinter ships with CPython and is only needed for the GUI.

## Quick start

```bash
# one image
qr-revive photo.jpg

# recover and open the link (http/https only)
qr-revive --open photo.jpg

# restrict auto-open to a domain and its subdomains
qr-revive --open --allow-domain example.com photo.jpg

# folders, globs and machine-readable output
qr-revive shots/ --json

# clipboard image (e.g. a screenshot)
qr-revive --clipboard --open

# watch a folder; new images are processed as they appear
qr-revive --watch ./inbox --open

# debug artifacts and a clean re-rendered QR
qr-revive photo.jpg --debug out/ --clean-out clean/
```

`python -m qr_revive ...` is equivalent if the console script is not on `PATH`.

### Python API

```python
from qr_revive import recover

result = recover("photo.jpg", max_seconds=20)
if result.ok:
    print(result.text)
    print(result.stage, result.version, result.ecc)
else:
    print("not recovered", result.attempts, "candidates")
```

### GUI and Windows launchers

```bash
qr-revive-gui
```

`contrib/windows/` contains drag-and-drop (`qr-drop.bat`), clipboard
(`qr-clip.bat`) and folder-watch (`qr-watch.bat`) launchers. Install the package
first. If `allowlist.txt` exists next to a launcher, its first line is used as
the allowed domain for auto-open.

## How it works

1. **Locate.** OpenCV detectors plus a run-length finder detector produce
   candidate quadrilaterals. A crop around each candidate bounds later work.
2. **Rectify.** The three finder patterns and the alignment pattern are matched
   with sub-pixel template correlation; a projective transform is refined
   iteratively. Module count is screened with the timing pattern.
3. **Restore.** The canonical image is contrast-normalised and deconvolved
   (Richardson-Lucy over a PSF sweep). A module-space binary MAP solver provides
   a second, differently-biased estimate.
4. **Rebuild.** Function patterns, format information and version information
   are forced to their ISO/IEC 18004 values. The 32 valid `(ECC, mask)` pairs are
   enumerated.
5. **Verify.** zxing-cpp decodes the rebuilt symbol. On failure, the least
   confident modules are flipped within a bounded search. The first checksum
   pass ends the search.

![search loop](docs/assets/qr-revive-loop.png)

![pipeline stages](docs/assets/pipeline-stages.png)

*Left to right: degraded input, rectified grid, Richardson-Lucy restoration,
sampled module matrix, rebuilt symbol.*

See [Architecture](docs/ARCHITECTURE.md) for the module map and design
rationale.

## Benchmarks

![recovery by degradation](docs/assets/benchmark-recovery.png)

Ten payloads across twelve degradation levels (ECC M, JPEG 55); `sigma` is
Gaussian blur in module widths. The baselines are stock zxing-cpp (inversion
enabled; the detector handles arbitrary rotation) and a naive Lanczos + unsharp
retry.

| px/module | blur sigma | stock | upscale | qr_revive |
|---:|---:|---:|---:|---:|
| 2.4 | 0.40 | 7/10 | 10/10 | **10/10** |
| 2.0 | 0.40 | 0/10 | 10/10 | **10/10** |
| 2.0 | 0.55 | 0/10 | 0/10 | **5/10** |
| 1.7 | 0.40 | 0/10 | 10/10 | **10/10** |
| 1.5 | 0.40 | 0/10 | 3/10 | **8/10** |
| **total (120)** | | **31/120** | **74/120** | **95/120** |

The upscale baseline is competitive at moderate blur; grid reconstruction is
what survives at 0.55 module blur, where upscaling has nothing left to sharpen.

**Latency:** median 0.01 s, p95 7.69 s. Easy inputs exit through the stock fast path immediately; failures spend the search budget until the deadline. The harness isolates each case in a child process, so a pathological native decoder call cannot stall a run.

A scene-level test (perspective, illumination gradient, downscaling, blur, JPEG)
recovered 10/10 images versus 2/10 for the stock decoder.

Full tables, the degradation model and statistical caveats are in
[Benchmarks](docs/BENCHMARKS.md) and [Methodology](docs/METHODOLOGY.md).
Reference CSV outputs are committed under [`docs/benchmarks/`](docs/benchmarks/).

## Limitations

- **Information limit.** Below roughly 1.5 pixels/module with 0.55 module blur,
  a level-M symbol exceeds its Reed-Solomon budget. The tool reports failure
  rather than guessing.
- **Non-Gaussian blur.** Strong motion blur or curvature is not modelled by the
  Gaussian PSF sweep; results degrade.
- **ECC level.** Level L symbols tolerate less damage than M/Q/H.
- **Version range.** Up to version 25 (117 modules) by default.
- **One symbol per image.** The current pipeline returns the best candidate; it
  does not enumerate multiple independent codes.
- **Synthetic benchmark.** The harness models defocus and sampling blur, not
  glare, halftoning or rolling shutter.

## Security

QR payloads and images are untrusted input. The tool opens only `http(s)` URLs,
rejects credentials, control characters and private/loopback addresses, escapes
terminal control sequences, and bounds file size, pixel count and runtime.
`--debug` and `--clean-out` persist recovered data; treat those directories as
sensitive, and run untrusted images in a sandbox.

See [SECURITY.md](SECURITY.md) for the threat model and reporting process.

## Project layout

```
src/qr_revive/      package (pipeline, geometry, restoration, oracle, CLI, GUI)
tests/              unit and end-to-end tests
benchmarks/         degradation harness (python -m benchmarks.run)
scripts/            demo / figure generation
examples/           minimal Python examples
docs/               architecture, methodology, benchmarks, generated diagrams
contrib/windows/    drag-and-drop, clipboard and watch launchers
```

## Contributing

Development setup, checks and pull-request expectations are in
[CONTRIBUTING.md](CONTRIBUTING.md). Run `ruff check .`, `ruff format --check .`
and `pytest -q` before submitting.

Do not commit `.env`, personal photos, recovered payloads, plans, local notes or
machine-specific paths. Use the git-ignored `private/` directory; CI and
pre-commit run `scripts/check_repo_hygiene.py` to catch common leaks.

## License

MIT. See [LICENSE](LICENSE). Brand logos in `docs/assets` remain the trademarks
of their owners; diagram icons come from devicon, svgl and Lucide.
