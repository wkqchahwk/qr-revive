"""End-to-end recovery pipeline."""

from __future__ import annotations

import time

import cv2
import numpy as np
import zxingcpp

from .geometry import refine, structure_score, warp_canonical
from .locate import locate
from .moddeconv import grad_binary
from .models import Result, Seed
from .oracle import attempt_decode
from .qrmatrix import ECC_NAMES, function_mask, read_format, size_from_version
from .restore import contrast_normalize, rl_deconvolve, sample_darkness, threshold_bits

MAX_VERSION = 25  # up to 117 modules per side
PPU = 10  # canonical pixels per module
BORDER = 4
SIGMAS_MOD = (0.42, 0.55, 0.70, 0.30, 0.90, 0.18)


def load_gray(path_or_img) -> np.ndarray:
    if isinstance(path_or_img, np.ndarray):
        img = path_or_img
    else:
        from .imageio import imread

        img = imread(path_or_img, cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(
                f"cannot read image (missing, unsupported, or too large): {path_or_img}"
            )
    if img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    from .safety import MAX_PIXELS

    if img.shape[0] * img.shape[1] > MAX_PIXELS:
        raise ValueError(
            f"image too large ({img.shape[1]}x{img.shape[0]}); limit is {MAX_PIXELS} pixels"
        )
    return img


def _fast_path(gray: np.ndarray):
    """Stock zxing on the raw image and a couple of upscales (cheap wins)."""
    variants = [gray]
    h, w = gray.shape
    pixels = h * w
    if max(h, w) < 1200:
        for s in (2, 4):
            if pixels * s * s <= 12_000_000:  # cap decoded pixels
                variants.append(
                    cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4)
                )
    for v in variants:
        for img in (v, 255 - v):
            try:
                r = zxingcpp.read_barcode(
                    img,
                    formats=zxingcpp.BarcodeFormat.QRCode,
                    try_rotate=False,
                    try_downscale=False,
                    try_invert=True,
                )
                if r is not None and r.text:
                    return r.text
            except Exception:
                pass
    return None


def _zxing_on_gray(img01, n: int):
    """Let zxing's own local binarizer try the restored canonical image."""
    img = np.clip(img01 * 255.0, 0, 255).astype(np.uint8)
    try:
        r = zxingcpp.read_barcode(
            img,
            formats=zxingcpp.BarcodeFormat.QRCode,
            try_rotate=False,
            try_downscale=False,
            try_invert=True,
        )
        if r is not None and r.text:
            return r.text
    except Exception:
        pass
    return None


def _version_screen(gray, seed: Seed, ppu: int = 5, top: int = 3):
    if seed.n_hint is not None:
        base = int(seed.n_hint)
        ns = [base]
        for d in (4, 8, 12, 16):
            for cand in (base - d, base + d):
                if 21 <= cand <= size_from_version(MAX_VERSION):
                    ns.append(cand)
    else:
        ns = [size_from_version(v) for v in range(1, MAX_VERSION + 1)]
    scored = []
    for n in ns:
        try:
            can = warp_canonical(gray, seed.quad, n, ppu=ppu)
        except cv2.error:
            can = None
        if can is None:
            continue
        scored.append((structure_score(can, n, ppu), n))
    scored.sort(key=lambda t: -t[0])
    return scored[:top]


def _matrix_quality(bits: np.ndarray, darkness: np.ndarray) -> float:
    """Heuristic 0..1 confidence that a sampled matrix is correct."""
    n = bits.shape[0]
    data = ~function_mask(n)
    conf = np.abs(darkness[data] - 0.5) * 2.0
    conf = float(np.clip(conf.mean(), 0, 1))
    ecc, mask, dist = read_format(bits)
    fmt = float(np.clip(1.0 - dist / 4.0, 0, 1))
    # timing pattern agreement measured on the sampled matrix itself
    ok = 0
    tot = 0
    for i in range(8, n - 8):
        e = 1 if i % 2 == 0 else 0
        ok += int(bits[6, i] == e) + int(bits[i, 6] == e)
        tot += 2
    timing = ok / max(tot, 1)
    return 0.5 * conf + 0.3 * fmt + 0.2 * timing


def _crop_around(gray: np.ndarray, quad: np.ndarray, margin: float = 0.30):
    h, w = gray.shape
    x0, y0 = quad.min(0)
    x1, y1 = quad.max(0)
    bw, bh = max(x1 - x0, 4), max(y1 - y0, 4)
    x0 = int(max(0, x0 - margin * bw))
    y0 = int(max(0, y0 - margin * bh))
    x1 = int(min(w, x1 + margin * bw + 1))
    y1 = int(min(h, y1 + margin * bh + 1))
    if x1 - x0 < 12 or y1 - y0 < 12:
        return gray, quad
    return gray[y0:y1, x0:x1], quad - np.array([x0, y0], np.float32)


def recover(
    path_or_img, max_seconds: float = 20.0, quick: bool = True, debug_dir=None, seed: int = 0
) -> Result:
    try:
        max_seconds = float(max_seconds)
    except (TypeError, ValueError):
        max_seconds = 20.0
    max_seconds = min(max(max_seconds, 0.1), 300.0)  # API-level clamp
    t0 = time.monotonic()
    deadline = t0 + max_seconds
    res = Result()
    gray = load_gray(path_or_img)
    if gray.size == 0:
        res.notes.append("empty image")
        return res

    if quick:
        txt = _fast_path(gray)
        if txt:
            res.text, res.ok, res.stage = txt, True, "stock-decoder"
            res.elapsed = time.monotonic() - t0
            return res

    seeds = locate(gray)
    res.notes.append(f"{len(seeds)} geometry seed(s)")
    if not seeds:
        res.elapsed = time.monotonic() - t0
        return res
    seeds.sort(key=lambda s: (s.source == "radial", -s.weight))

    # ---- geometry: screen versions, refine, score -------------------------
    geo = []
    for sd in seeds[:7]:
        if time.monotonic() - t0 > max_seconds * 0.40:
            break
        view, quad = _crop_around(gray, sd.quad)
        for coarse, n in _version_screen(view, Seed(quad=quad, source=sd.source, n_hint=sd.n_hint)):
            best_ref = None
            for use_align in (True, False) if n >= 25 else (False,):
                try:
                    can, fscore = refine(view, quad, n, ppu=PPU, iters=4, use_align=use_align)
                except (cv2.error, np.linalg.LinAlgError):
                    continue
                if can is None:
                    continue
                ss = structure_score(can, n, PPU)
                q = 0.50 * ss + 0.30 * max(fscore, 0.0) + 0.20 * coarse
                if best_ref is None or q > best_ref[0]:
                    best_ref = (q, can, fscore, ss)
            if best_ref is None:
                continue
            q, can, fscore, ss = best_ref
            geo.append((q, n, sd, can, fscore, ss))
    geo.sort(key=lambda t: -t[0])
    # keep distinct (n, location) pairs
    uniq = []
    for g in geo:
        if all(
            not (g[1] == u[1] and np.linalg.norm(g[2].quad.mean(0) - u[2].quad.mean(0)) < 3)
            for u in uniq
        ):
            uniq.append(g)
    geo = uniq[:6]
    res.notes.append(f"{len(geo)} rectified candidate(s)")
    if not geo:
        res.elapsed = time.monotonic() - t0
        return res

    attempts = 0
    candidates = []  # (quality, n, geo, bits, darkness, restored)

    def try_matrix(bits, dark, q, n, sd, can, restored, max_flips=0, thorough=True):
        nonlocal attempts
        attempts += 1
        txt, info = attempt_decode(
            bits,
            dark,
            max_flips=max_flips,
            seed=seed + attempts,
            thorough=thorough,
            deadline=deadline,
        )
        if txt:
            return txt, info
        mq = _matrix_quality(bits, dark)
        candidates.append((0.6 * q + 0.4 * mq, n, sd, bits, dark, restored))
        return None, None

    # ---- phase A: cheap, broad sweep --------------------------------------
    for q, n, sd, can, _fscore, _ss in geo:
        if time.monotonic() - t0 > max_seconds * 0.65:
            break
        c01 = contrast_normalize(can)
        for sigma in (0.45, 0.65, 0.30, 0.85):
            if time.monotonic() - t0 > max_seconds * 0.65:
                break
            dec = rl_deconvolve(c01, sigma * PPU, iters=16)
            gz = _zxing_on_gray(dec, n)
            if gz:
                bits = threshold_bits(sample_darkness(dec, n, BORDER, PPU, 0.45), "otsu")
                return _finish(
                    res, gz, {"stage": "zxing-canonical"}, n, sd, can, dec, bits, attempts + 1, t0
                )
            dark = sample_darkness(dec, n, BORDER, PPU, 0.45)
            bits = threshold_bits(dark, "otsu")
            out = try_matrix(bits, dark, q, n, sd, can, dec, max_flips=0, thorough=False)
            if out[0]:
                return _finish(res, out[0], out[1], n, sd, can, dec, bits, attempts, t0)
        # module-space solver on the un-deconvolved samples (different error pattern)
        dark0 = sample_darkness(c01, n, BORDER, PPU, 0.5)
        M = grad_binary(dark0, 0.55, lam=0.06, mu=0.3, iters=140)
        bits = (M > 0.5).astype(np.uint8)
        out = try_matrix(bits, M, q, n, sd, can, M, max_flips=0, thorough=False)
        if out[0]:
            return _finish(res, out[0], out[1], n, sd, can, M, bits, attempts, t0)

    candidates.sort(key=lambda t: -t[0])
    res.notes.append(f"{len(candidates)} matrix candidate(s)")
    res.attempts = attempts

    # ---- phase B: format enumeration, then uncertain-module search --------
    seen = set()
    for _cq, n, sd, bits, dark, restored in candidates[:6]:
        if time.monotonic() - t0 > max_seconds:
            break
        txt, info = attempt_decode(bits, dark, max_flips=0, thorough=True, deadline=deadline)
        attempts += 1
        if txt:
            can = next((g[3] for g in geo if g[1] == n), None)
            return _finish(res, txt, info, n, sd, can, restored, bits, attempts, t0)

    for _cq, n, sd, bits, dark, _restored in candidates[:3]:
        if time.monotonic() - t0 > max_seconds:
            break
        key = (n, int(bits.sum()))
        if key in seen:
            continue
        seen.add(key)
        txt, info = attempt_decode(
            bits,
            dark,
            max_flips=1000,
            seed=seed + attempts + 7,
            thorough=False,
            deadline=deadline,
        )
        attempts += 1
        if txt:
            can = next((g[3] for g in geo if g[1] == n), None)
            return _finish(res, txt, info, n, sd, can, dark, bits, attempts, t0)

    res.elapsed = time.monotonic() - t0
    res.attempts = attempts
    if candidates:
        best = candidates[0]
        res.quality = best[0]
        res.debug = {"bits": best[3], "restored": best[5]}
    return res


def _finish(res, text, info, n, sd, can, restored, bits, attempts, t0):
    res.text = text
    res.ok = True
    res.stage = f"reconstruct/{info.get('stage')}"
    res.version = (n - 17) // 4
    res.modules = n
    res.seed_source = sd.source
    res.elapsed = time.monotonic() - t0
    res.attempts = attempts
    e, _m, _d = read_format(bits)
    res.ecc = ECC_NAMES.get(e, "?")
    res.debug = {"canonical": can, "restored": restored, "bits": bits}
    return res


def clean_render(text: str, path: str, box: int = 12) -> bool:
    """Write a pristine re-rendering of the recovered payload."""
    try:
        import qrcode

        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=box, border=4
        )
        qr.add_data(text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("L")
        img.save(path)
        return True
    except Exception:
        return False
