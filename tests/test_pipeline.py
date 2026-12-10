"""End-to-end tests on physically simulated degradations."""

import time

import numpy as np
import pytest
from benchmarks.synthetic import degrade, render

from qr_revive.oracle import attempt_decode
from qr_revive.pipeline import recover
from qr_revive.qrmatrix import _format_positions, function_mask

URL = "https://youtu.be/dQw4w9WgXcQ"


def _true_bits():
    import qrcode

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=20, border=4)
    qr.add_data(URL)
    qr.make(fit=True)
    img = np.array(qr.make_image(fill_color="black", back_color="white").convert("L"))
    n = qr.modules_count
    b = np.zeros((n, n), np.uint8)
    for j in range(n):
        for i in range(n):
            b[j, i] = 1 if img[(j + 4) * 20 + 10, (i + 4) * 20 + 10] < 128 else 0
    return b, n


def test_oracle_format_enumeration():
    """Corrupt the BCH format field: the true (ECC, mask) must still be found."""
    bits, n = _true_bits()
    broken = bits.copy()
    p = _format_positions(n)
    for r, c in p[:4] + p[15:19]:
        broken[r, c] ^= 1
    txt, info = attempt_decode(broken, None, max_flips=0, thorough=True)
    assert txt == URL
    assert info["stage"] == "format-enum"


def test_oracle_never_returns_wrong_payload():
    """Random data corruption must yield either the truth or a clean failure."""
    bits, n = _true_bits()
    rng = np.random.default_rng(0)
    data = np.argwhere(~function_mask(n))
    for _ in range(30):
        broken = bits.copy()
        for idx in rng.choice(len(data), size=len(data) // 8, replace=False):
            r, c = data[idx]
            broken[r, c] ^= 1
        dark = rng.uniform(0, 1, size=bits.shape).astype(np.float32)
        txt, _info = attempt_decode(broken, dark, max_flips=60, thorough=True)
        assert txt in (None, URL)


@pytest.mark.slow
def test_recover_moderate_blur():
    img, n, ver = render(URL)
    deg = degrade(img, ppm=2.0, sigma_mod=0.40, seed=3)
    res = recover(deg, max_seconds=15, quick=False)
    assert res.ok and res.text == URL
    assert res.stage.startswith("reconstruct")


@pytest.mark.slow
def test_recover_hard_blur():
    img, n, ver = render(URL)
    deg = degrade(img, ppm=1.7, sigma_mod=0.45, seed=7)
    res = recover(deg, max_seconds=15, quick=False)
    assert res.ok and res.text == URL


def test_attempt_decode_respects_deadline():
    bits, _n = _true_bits()
    darkness = bits.astype(np.float32) * 0.9 + 0.05
    txt, info = attempt_decode(bits, darkness, max_flips=1000, deadline=time.monotonic() - 1)
    assert txt is None
    assert info.get("deadline_hit") is True
