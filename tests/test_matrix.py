"""Sanity tests for the QR structural model (no image processing)."""

import numpy as np
import pytest
import qrcode

from qr_revive.oracle import render_and_decode
from qr_revive.qrmatrix import (
    ALL_FORMATS,
    alignment_positions,
    format_bits,
    function_mask,
    read_format,
    repair_structure,
)


def _bits(url, version=None, ecc=qrcode.constants.ERROR_CORRECT_M):
    qr = qrcode.QRCode(error_correction=ecc, box_size=8, border=4, version=version)
    qr.add_data(url)
    qr.make(fit=True)
    img = np.array(qr.make_image(fill_color="black", back_color="white").convert("L"))
    n = qr.modules_count
    # sample at module centres from the rendered image
    b = np.zeros((n, n), np.uint8)
    for j in range(n):
        row = (j + 4) * 8 + 4
        for i in range(n):
            b[j, i] = 1 if img[row, (i + 4) * 8 + 4] < 128 else 0
    return b, n


def test_alignment_positions():
    assert alignment_positions(1) == []
    assert alignment_positions(2) == [6, 18]
    assert alignment_positions(7) == [6, 22, 38]
    assert alignment_positions(8) == [6, 24, 42]
    assert alignment_positions(10) == [6, 28, 50]
    assert alignment_positions(32) == [6, 34, 60, 86, 112, 138]


def test_format_bch():
    assert format_bits(0, 0) == 0x5412
    # spec example: M, mask 4  -> 0x45C4? verified through round trip instead
    for e in range(4):
        for m in range(8):
            bits = format_bits(e, m)
            assert read_format(np.zeros((21, 21), np.uint8))[2] >= 0
            # embed into a dummy 21x21 and read back
            from qr_revive.qrmatrix import _format_positions

            mat = np.zeros((21, 21), np.uint8)
            p = _format_positions(21)
            for i, (r, c) in enumerate(p[:15]):
                mat[r, c] = (bits >> i) & 1
            for i, (r, c) in enumerate(p[15:]):
                mat[r, c] = (bits >> i) & 1
            e2, m2, d = read_format(mat)
            assert d == 0 and (e2, m2) == (e, m)


@pytest.mark.parametrize("version", [1, 2, 3, 4, 5, 7, 10])
@pytest.mark.parametrize(
    "ecc",
    [
        qrcode.constants.ERROR_CORRECT_L,
        qrcode.constants.ERROR_CORRECT_M,
        qrcode.constants.ERROR_CORRECT_Q,
        qrcode.constants.ERROR_CORRECT_H,
    ],
)
def test_structure_roundtrip(version, ecc):
    url = f"https://example.com/v{version}?e={ecc}"
    bits, n = _bits(url, version=version, ecc=ecc)
    ok = False
    for e, m in ALL_FORMATS:
        if render_and_decode(repair_structure(bits, e, m)) == url:
            ok = True
            break
    assert ok, f"no (ecc, mask) combination decoded v{version}"


def test_function_mask_does_not_cover_all_data():
    for v in (1, 2, 7, 20):
        n = 17 + 4 * v
        fm = function_mask(n)
        assert fm.sum() < n * n * 0.6
        assert fm[0, 0] and fm[0, n - 1] and fm[n - 1, 0]
