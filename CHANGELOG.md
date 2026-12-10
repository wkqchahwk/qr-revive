# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-10

### Added

- Module-grid reconstruction pipeline: candidate localisation, sub-pixel
  homography refinement, Richardson-Lucy and module-space MAP restoration,
  structural QR rebuild, and a zxing-cpp Reed-Solomon verification oracle.
- Version screening from timing patterns; 32-way `(ECC, mask)` enumeration and
  a bounded uncertain-bit search.
- Fast path using stock zxing on scaled variants, with early exit.
- CLI (`qr-revive`), Python API, and a Tkinter GUI (`qr-revive-gui`).
- Benchmark harness with physically motivated degradation
  (`python -m benchmarks.run`), an upscale/unsharp baseline, an ECC-level sweep,
  a component ablation, and a qualitative pipeline-stage figure.
- Reference benchmark outputs committed under `docs/benchmarks/` so the tables
  and plots are auditable.
- Architecture and methodology documentation, with generated diagrams.
- Windows drag-and-drop / clipboard / folder-watch launchers in
  `contrib/windows/`.

### Security

- URL validation and optional domain allowlisting for `--open`; private,
  loopback and link-local hosts are rejected.
- Terminal control-character escaping for human-readable output.
- Input limits (64 MiB / 80 MP) and a bounded time budget.
- Safe filenames for debug and re-rendered outputs.
- `SECURITY.md` documents the threat model and untrusted-input guidance.

### Changed

- All public documentation, CLI/GUI strings and test fixtures are English.
  The Korean README translation was removed so the repository has a single
  public language.

### Fixed

- The format and bit-flip search now checks a monotonic deadline, so a
  pathological candidate cannot overrun `--max-seconds`.
- Benchmark cases run in a child process with a hard timeout; a native decoder
  stall is recorded as a failure instead of hanging the run.

