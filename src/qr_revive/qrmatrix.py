"""QR symbol structure: version info, format info, function patterns, synthetic rendering.

The decoder (zxing) is used as a *verification oracle*: we rebuild the module
matrix (including all structural/function patterns), render it as a clean
symbol and ask zxing whether the Reed-Solomon checksum passes. That lets us
search over uncertain modules while guaranteeing we never emit a corrupted URL.
"""

from __future__ import annotations

import cv2
import numpy as np


# ---------------------------------------------------------------- version math
def version_from_size(n: int) -> int:
    return (n - 17) // 4


def size_from_version(v: int) -> int:
    return 17 + 4 * v


def alignment_positions(v: int) -> list[int]:
    """Row/column centers of alignment patterns (ISO/IEC 18004, via nayuki)."""
    if v == 1:
        return []
    num = v // 7 + 2
    step = 26 if v == 32 else int(np.ceil((v * 4 + 4) / (num * 2 - 2))) * 2
    res = [6]
    pos = size_from_version(v) - 7
    while len(res) < num:
        res.insert(1, pos)
        pos -= step
    return sorted(res)


def _bch(data: int, poly: int, deg: int) -> int:
    rem = data << deg
    for i in range(data.bit_length() - 1, -1, -1):
        if (rem >> (i + deg)) & 1:
            rem ^= poly << i
    return rem


def version_bits(v: int) -> int:
    return (v << 12) | _bch(v, 0x1F25, 12)


def format_bits(ecc: int, mask: int) -> int:
    data = ((ecc << 3) | mask) & 0x1F
    return (((data << 10) | _bch(data, 0x537, 10)) ^ 0x5412) & 0x7FFF


ECC_BITS = {"L": 1, "M": 0, "Q": 3, "H": 2}
ECC_NAMES = {v: k for k, v in ECC_BITS.items()}

ALL_FORMATS = [(e, m) for e in range(4) for m in range(8)]


def decode_format(bits15: int) -> tuple[int, int, int]:
    """Nearest valid format string -> (ecc, mask, hamming_distance)."""
    best = None
    for e in range(4):
        for m in range(8):
            d = bin(format_bits(e, m) ^ bits15).count("1")
            if best is None or d < best[0]:
                best = (d, e, m)
    return best[1], best[2], best[0]


# ------------------------------------------------------------ function patterns
def function_mask(n: int) -> np.ndarray:
    """True for modules whose value is fully determined by the QR spec."""
    m = np.zeros((n, n), bool)
    # finder patterns + separators
    for r0, c0 in ((0, 0), (0, n - 8), (n - 8, 0)):
        m[r0 : r0 + 8, c0 : c0 + 8] = True
    # timing patterns
    m[6, :] = True
    m[:, 6] = True
    # alignment patterns
    v = version_from_size(n)
    pos = alignment_positions(v)
    if pos:
        for r in pos:
            for c in pos:
                if (r == 6 and c == 6) or (r == 6 and c == n - 7) or (r == n - 7 and c == 6):
                    continue
                m[r - 2 : r + 3, c - 2 : c + 3] = True
    # format info (both copies) + always-dark module
    fmt_pos = _format_positions(n)
    for r, c in fmt_pos:
        m[r, c] = True
    m[n - 8, 8] = True
    # version info
    if v >= 7:
        for i in range(18):
            a = n - 11 + i % 3
            b = i // 3
            m[b, a] = True
            m[a, b] = True
    return m


def _format_positions(n: int) -> list[tuple[int, int]]:
    p = [(i, 8) for i in range(6)]
    p += [(7, 8), (8, 8), (8, 7)]
    p += [(8, 14 - i) for i in range(9, 15)]
    p += [(8, n - 1 - i) for i in range(8)]
    p += [(n - 15 + i, 8) for i in range(8, 15)]
    return p


def _draw_alignment(mat: np.ndarray, r: int, c: int) -> None:
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            dark = max(abs(dr), abs(dc)) == 2 or (dr == 0 and dc == 0)
            mat[r + dr, c + dc] = 1 if dark else 0


def repair_structure(bits: np.ndarray, ecc: int, mask: int) -> np.ndarray:
    """Return a copy with every function pattern forced to its spec value.

    Data modules are left untouched: they stay masked, which is fine because the
    decoder unmasks using the (declared) format information we inject.
    """
    n = bits.shape[0]
    v = version_from_size(n)
    out = bits.astype(np.uint8).copy()

    finder = np.array(
        [
            [1, 1, 1, 1, 1, 1, 1],
            [1, 0, 0, 0, 0, 0, 1],
            [1, 0, 1, 1, 1, 0, 1],
            [1, 0, 1, 1, 1, 0, 1],
            [1, 0, 1, 1, 1, 0, 1],
            [1, 0, 0, 0, 0, 0, 1],
            [1, 1, 1, 1, 1, 1, 1],
        ],
        np.uint8,
    )
    out[0:7, 0:7] = finder
    out[0:7, n - 7 : n] = finder
    out[n - 7 : n, 0:7] = finder
    # separators (white)
    out[7, 0:8] = 0
    out[0:8, 7] = 0
    out[7, n - 8 : n] = 0
    out[0:8, n - 8] = 0
    out[n - 8, 0:8] = 0
    out[n - 8 : n, 7] = 0

    # timing
    for i in range(8, n - 8):
        out[6, i] = 1 if i % 2 == 0 else 0
        out[i, 6] = 1 if i % 2 == 0 else 0

    # alignment
    pos = alignment_positions(v)
    for r in pos:
        for c in pos:
            if (r == 6 and c == 6) or (r == 6 and c == n - 7) or (r == n - 7 and c == 6):
                continue
            _draw_alignment(out, r, c)

    # version info
    if v >= 7:
        vb = version_bits(v)
        for i in range(18):
            bit = (vb >> i) & 1
            a = n - 11 + i % 3
            b = i // 3
            out[b, a] = bit
            out[a, b] = bit

    # format info (both copies)
    fb = format_bits(ecc, mask)
    for i, (r, c) in enumerate(_format_positions(n)[:15]):
        out[r, c] = (fb >> i) & 1
    for i, (r, c) in enumerate(_format_positions(n)[15:]):
        out[r, c] = (fb >> i) & 1
    out[n - 8, 8] = 1
    return out


def read_format(bits: np.ndarray) -> tuple[int, int, int]:
    n = bits.shape[0]
    p = _format_positions(n)
    cop1 = 0
    for i, (r, c) in enumerate(p[:15]):
        cop1 |= (int(bits[r, c]) & 1) << i
    cop2 = 0
    for i, (r, c) in enumerate(p[15:]):
        cop2 |= (int(bits[r, c]) & 1) << i
    e1, m1, d1 = decode_format(cop1)
    e2, m2, d2 = decode_format(cop2)
    return (e1, m1, d1) if d1 <= d2 else (e2, m2, d2)


# ------------------------------------------------------------------- rendering
def render_matrix(bits: np.ndarray, border: int = 4, scale: int = 8) -> np.ndarray:
    img = np.where(bits.astype(bool), 0, 255).astype(np.uint8)
    img = np.pad(img, border, constant_values=255)
    if scale != 1:
        img = np.repeat(np.repeat(img, scale, axis=0), scale, axis=1)
    return img


def sample_matrix(
    darkness: np.ndarray, n: int, border: int = 4, ppu: int = 12, frac: float = 0.5
) -> np.ndarray:
    """Average darkness over the central `frac` of every module (vectorised)."""
    h, w = darkness.shape
    axis = (np.arange(n, dtype=np.float32) + border + 0.5) * ppu
    offs = (np.linspace(-0.5, 0.5, 5) * frac * ppu).astype(np.float32)
    acc = np.zeros((n, n), np.float32)
    mx_base = np.tile(axis[None, :], (n, 1))
    my_base = np.tile(axis[:, None], (1, n))
    for dy in offs:
        for dx in offs:
            mx = np.clip(mx_base + dx, 0, w - 1)
            my = np.clip(my_base + dy, 0, h - 1)
            acc += cv2.remap(darkness, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return acc / 25.0
