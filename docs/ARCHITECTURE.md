# Architecture

`qr_revive` treats recovery as **hypothesis search over QR symbol grids**, not
as image enhancement. A decoder is used only as a verifier: a candidate is
accepted when zxing's Reed-Solomon checksum passes.

## Two views

1. **Control flow — search loop with early exit.** Candidates are generated
   from geometry seeds, module counts, restoration parameters, `(ECC, mask)`
   combinations and uncertain-bit flips. The first candidate that passes the
   checksum leaves the loop.
2. **Data flow — per-candidate path.** Each candidate is rectified, restored,
   sampled, rebuilt as a legal QR symbol and verified.

![search loop](assets/qr-revive-loop.png)

![per-candidate path](assets/qr-revive-pipeline.png)

## Modules

| Module | Responsibility |
|---|---|
| `locate.py` | OpenCV detectors plus a blur-tolerant run-length finder detector; candidate triples and quads |
| `geometry.py` | Projective rectification, sub-pixel template alignment, timing-score, polarity detection |
| `restore.py` | Percentile normalisation, Richardson-Lucy deconvolution, module sampling, confidence |
| `moddeconv.py` | Module-space Wiener filter and a binary-prior (ICM) MAP solver |
| `qrmatrix.py` | Version/alignment/format tables, function-pattern repair, synthetic rendering |
| `oracle.py` | zxing checksum oracle, `(ECC, mask)` enumeration, bounded uncertain-bit search |
| `pipeline.py` | Candidate orchestration, two-phase search, early exit |
| `models.py` | `Seed` and `Result` value objects |
| `safety.py` | URL validation, terminal escaping, filename and image-size limits |
| `imageio.py` | Unicode-safe image I/O |
| `clipboard.py` | Clipboard image input |
| `cli.py` / `gui.py` | Command line and Tkinter front ends |

## Module dependencies

```mermaid
flowchart LR
  cli[cli] --> pipeline[pipeline]
  cli --> safety[safety]
  cli --> clipboard[clipboard]
  cli --> imageio[imageio]
  gui[gui] --> pipeline
  gui --> safety
  gui --> imageio

  pipeline --> locate[locate]
  pipeline --> geometry[geometry]
  pipeline --> restore[restore]
  pipeline --> moddeconv[moddeconv]
  pipeline --> qrmatrix[qrmatrix]
  pipeline --> oracle[oracle]
  pipeline --> models[models]

  locate --> geometry
  locate --> models
  oracle --> qrmatrix
```

## Per-candidate data flow

```mermaid
flowchart LR
  A[source image] --> B[locate]
  B --> C[rectify + refine]
  C --> D[restore: RL / MAP]
  D --> E[sample modules]
  E --> F[rebuild legal QR]
  F --> G{zxing RS}
  G -- fail --> H[flip low-confidence bits]
  H --> G
  G -- pass --> I[payload]
```

## Search loop

```mermaid
flowchart TD
  A[image] --> B{stock zxing fast path}
  B -- hit --> Z[payload]
  B -- miss --> C[candidate generator]
  C --> D[candidate pipeline]
  D --> E{RS checksum}
  E -- fail --> C
  E -- pass --> Z
```

The candidate axes are:

- geometry seeds (OpenCV quads, custom finder triples),
- module count (`21, 25, ... 117`) screened by the timing pattern,
- restoration: RL deconvolution over `sigma` plus the module-space MAP solver,
- `(ECC, mask)`: 32 valid format combinations,
- uncertain bits: 1-3 flips over the least confident modules.

## Design decisions

**Why reconstruct the grid instead of upscaling.** At two pixels per module the
module boundaries carry the information; resampling the symbol onto its own
grid removes rotation/perspective and lets deconvolution act in module space.
Naive upscaling cannot recover a lattice that was never sampled.

**Why zxing as an oracle.** Reed-Solomon verification makes the search safe:
no candidate is reported unless the symbol checksum passes. The search can
therefore be aggressive without producing fabricated URLs.

**Why both RL and MAP.** Richardson-Lucy is a linear inverse filter with
ringing; the binary MAP solver imposes the QR's piecewise-constant prior. They
fail differently, which is useful in an early-exit search.

**Why early exit.** Most photographs are solved by the fast path or the first
few candidates. Expensive steps (bit-flip search, MAP) only run when cheaper
hypotheses fail.

## Budgets

- Input file: 64 MiB; decoded image: 80 MP.
- Search wall clock: 0-300 s, default 15 s.
- Canonical grid: 10 px/module, up to version 25.
- Bit-flip search: bounded by the candidate budget, not by enumerating all
  subsets.

## Extension points

- PSF estimation from finder-pattern edges instead of a sigma sweep.
- Reed-Solomon erasure/soft-decision decoding using module confidence.
- Multi-frame alignment and averaging.
- Optional VLM proposal plus re-encoding verification for payloads near the
  information limit.
