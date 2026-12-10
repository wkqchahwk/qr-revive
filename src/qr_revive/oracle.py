"""Decode attempts against rebuilt QR matrices, using zxing as a checksum oracle."""

from __future__ import annotations

import itertools
import time

import numpy as np
import zxingcpp

from .qrmatrix import ALL_FORMATS, function_mask, read_format, render_matrix, repair_structure
from .restore import confidence


def _decode_image(img: np.ndarray):
    try:
        r = zxingcpp.read_barcode(
            img,
            formats=zxingcpp.BarcodeFormat.QRCode,
            try_rotate=False,
            try_downscale=False,
            try_invert=False,
        )
    except Exception:
        return None
    if r is None:
        return None
    return r.text or None


def render_and_decode(bits: np.ndarray, scale: int = 3, border: int = 4):
    return _decode_image(render_matrix(bits, border=border, scale=scale))


def attempt_decode(
    bits: np.ndarray,
    darkness: np.ndarray | None = None,
    max_flips: int = 0,
    seed: int = 0,
    thorough: bool = True,
    deadline: float | None = None,
):
    """Try a sampled matrix. Returns (text, info) on success, else (None, info).

    Function patterns are restored to spec values before every attempt, so the
    decoder only ever sees a *legal* QR symbol; a successful zxing read therefore
    proves the Reed-Solomon checksum passed.

    ``deadline`` is a ``time.monotonic()`` value. It bounds the expensive
    format/flip searches even when a single candidate would otherwise overrun
    the pipeline's wall-clock budget.
    """
    n = bits.shape[0]
    info = {"stage": None, "flips_tried": 0, "format_ok": False}

    def expired() -> bool:
        return deadline is not None and time.monotonic() >= deadline

    if expired():
        info["deadline_hit"] = True
        return None, info

    bits = bits.astype(np.uint8)

    ecc, mask, dist = read_format(bits)
    info["format_dist"] = dist
    # A BCH-valid format field is almost always right; otherwise enumerate.
    if dist <= 2:
        txt = render_and_decode(repair_structure(bits, ecc, mask))
        if txt:
            info.update(stage="format", ecc=ecc, mask=mask, format_ok=True)
            return txt, info
        info["format_ok"] = True
        if not thorough and max_flips <= 0:
            return None, info
        order = [(ecc, mask)]
        if dist <= 1:
            order += [f for f in ALL_FORMATS if f != (ecc, mask)][:0]
    else:
        if not thorough:
            return None, info
        order = ALL_FORMATS

    for e, m in order:
        if expired():
            info["deadline_hit"] = True
            return None, info
        txt = render_and_decode(repair_structure(bits, e, m))
        if txt:
            info.update(stage="format-enum", ecc=e, mask=m)
            return txt, info

    if darkness is None or max_flips <= 0 or expired():
        info["deadline_hit"] = expired()
        return None, info

    # ---- uncertain-module search -------------------------------------------
    data = ~function_mask(n)
    pos = np.argwhere(data)
    if len(pos) == 0:
        return None, info
    conf = confidence(darkness)[data]
    order_i = np.argsort(conf)  # most uncertain first
    K = min(len(order_i), 72)
    idx = order_i[:K]
    rng = np.random.default_rng(seed)
    base_data = bits.copy()
    fmt = (ecc, mask) if dist <= 2 else read_format(bits)[:2]
    flips_tried = 0

    def try_flip(sel):
        nonlocal flips_tried
        if expired():
            return None
        m = base_data.copy()
        for t in sel:
            r, c = pos[t]
            m[r, c] ^= 1
        flips_tried += 1
        return render_and_decode(repair_structure(m, *fmt))

    for r in range(1, min(K, 10) + 1):
        if flips_tried >= max_flips or expired():
            break
        txt = try_flip(idx[:r])
        if txt:
            info.update(stage="flip-top", flips_tried=flips_tried)
            return txt, info

    # exhaustive pairs/triples over the most uncertain modules: at 97-99% bit
    # accuracy the residual errors are few, so this beats random sampling.
    P2 = min(K, 20)
    for a, b in itertools.combinations(range(P2), 2):
        if flips_tried >= max_flips or expired():
            break
        txt = try_flip((idx[a], idx[b]))
        if txt:
            info.update(stage="flip-pair", flips_tried=flips_tried)
            return txt, info
    P3 = min(K, 13)
    if flips_tried < max_flips and not expired():
        for a, b, c in itertools.combinations(range(P3), 3):
            if flips_tried >= max_flips or expired():
                break
            txt = try_flip((idx[a], idx[b], idx[c]))
            if txt:
                info.update(stage="flip-triple", flips_tried=flips_tried)
                return txt, info

    weights = np.exp(-np.arange(K) / max(K / 3.0, 1.0))
    weights /= weights.sum()
    plans = []
    for r in (2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20):
        plans += [r] * max(1, int(50 / r))
    rng.shuffle(plans)
    for r in plans:
        if flips_tried >= max_flips or expired():
            break
        sel = rng.choice(K, size=min(r, K), replace=False, p=weights)
        txt = try_flip(sel)
        if txt:
            info.update(stage="flip-random", flips_tried=flips_tried)
            return txt, info
    info["deadline_hit"] = expired()
    info["flips_tried"] = flips_tried
    return None, info
