# Methodology

The benchmark is deliberately **physical** rather than a set of hand-picked
screenshots. Each case is generated from a fresh QR rendering and a degradation
model whose severity is expressed in module widths.

## Degradation model

1. Render the payload with `qrcode` at 20 px/module (ECC M by default).
2. Apply a Gaussian optical blur **at that resolution**, with
   `sigma = sigma_mod * 20` pixels. `sigma_mod` is therefore blur relative to a
   module, independent of the final image size.
3. Area-downsample to the target pixels per module (`ppm`), which models the
   sensor sampling aperture.
4. Rotate by 2.5 degrees and pad with white.
5. Add Gaussian sensor noise (`sigma = 1.5` levels).
6. JPEG-encode at quality 55.

This ordering matters: blurring after downsampling would overstate the
difficulty for small images, and downsampling before blurring would hide the
sampling aperture.

## Metrics

- **Exact payload match**, not merely "a QR was decoded". A wrong payload is a
  failure.
- **Stock baseline**: zxing-cpp on the raw image with inversion enabled.
  Ninety-degree rotation and downscale retries are disabled so a pathological
  native call cannot dominate the benchmark.
- **Upscale baseline**: Lanczos 2-4x plus unsharp-mask retries, the obvious
  first attempt at a blurry QR.
- **Latency**: wall clock for the full call, including the fast path.

`qr_revive` only returns text after zxing's Reed-Solomon checksum passes, so a
reported success is a valid symbol by construction.

## Oracle-geometry study

To separate geometry error from restoration error, the true projective
transform was supplied and only the module values were estimated:

| blur sigma (modules) | raw box sampling | RL deconvolution |
|---:|---:|---:|
| 0.25 | 0.980 | **0.999** |
| 0.35 | 0.909 | **0.992** |
| 0.45 | 0.870 | **0.961** |
| 0.55 | 0.848 | **0.909** |

(2.0 px/module, four payloads; numbers are bit accuracy against the ground-truth
module matrix.) Deconvolution roughly halves the bit error rate, but at
`sigma >= 0.55` the remaining errors still exceed a level-M Reed-Solomon
budget.

## Geometry sensitivity

With OpenCV corner estimates, the reprojection error against the true symbol
corners was 0.2-1.2 modules; sampling with those corners collapsed bit accuracy
to near chance. Three-finder plus alignment-pattern sub-pixel refinement
recovered 0.9-1.0 bit accuracy in the same cases. This is why the alignment
stage receives more engineering effort than the deconvolution stage.

## Validity and caveats

- The model covers defocus and sampling blur. It does **not** model motion
  blur, glare, curved prints, or rolling-shutter distortion.
- Each level uses ten payloads and one repetition; confidence intervals are
  wide. Treat the table as a comparative signal, not a specification.
- The default ECC is M. Q/H symbols tolerate more module errors and recover at
  harsher settings; L symbols recover less.
- The synthetic QR renderer uses the same `qrcode` library as the decoder
  oracle, which can favour clean, axis-aligned module edges. Real prints add
  halftoning and ink spread.
- The reference grid uses an 8 s wall-clock budget. Borderline candidates can
  flip on a slower machine, so success counts are lower bounds under that
  budget. The oracle search enforces the deadline internally; the harness also
  isolates each case in a child process with a hard timeout so a pathological
  native call cannot stall a run.

## Reproduce

```bash
python -m benchmarks.run --per-payload 1 --max-seconds 8 \
  --levels "2.4:0.25,2.4:0.4,2.4:0.55,2.0:0.25,2.0:0.4,2.0:0.55,1.7:0.25,1.7:0.4,1.7:0.55,1.5:0.25,1.5:0.4,1.5:0.55"
```

The harness writes `benchmarks/out/results.json`, `results.csv` and the
degraded inputs so every number can be inspected.
