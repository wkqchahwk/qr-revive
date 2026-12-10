"""Module-space restoration: deconvolve the sampled module grid directly.

Working in module space is cheap and lets us treat QR modules as what they are:
a binary image blurred by the (known-ish) optical PSF. Two solvers are provided:

* Wiener inverse filter - fast, needs a noise-to-signal ratio.
* Gradient descent with a double-well (binary) prior - a mean-field MAP estimate.
"""

from __future__ import annotations

import cv2
import numpy as np


def _kern1d(sigma: float):
    r = max(1, int(np.ceil(3 * sigma)))
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-x * x / (2 * sigma * sigma))
    k /= k.sum()
    return k, r


def _conv_same(img: np.ndarray, k: np.ndarray) -> np.ndarray:
    r = len(k) // 2
    h, w = img.shape
    p = cv2.copyMakeBorder(img.astype(np.float32), r, r, r, r, cv2.BORDER_REPLICATE)
    out = cv2.filter2D(p, -1, np.outer(k, k), borderType=cv2.BORDER_REPLICATE)
    return out[r : r + h, r : r + w]


def wiener(y: np.ndarray, sigma: float, nsr: float = 0.01) -> np.ndarray:
    n = y.shape[0]
    k, r = _kern1d(sigma)
    L = len(k)
    K = np.zeros((n, n), np.float32)
    K[:L, :L] = np.outer(k, k)
    K = np.roll(K, (-r, -r), axis=(0, 1))
    H = np.fft.fft2(K)
    Y = np.fft.fft2(y - y.mean())
    M = np.real(np.fft.ifft2(np.conj(H) * Y / (np.abs(H) ** 2 + nsr)))
    return M + y.mean()


def grad_binary(
    y: np.ndarray,
    sigma: float,
    lam: float = 0.06,
    mu: float = 0.3,
    iters: int = 150,
    step: float = 0.5,
) -> np.ndarray:
    M = np.clip(y, 0.0, 1.0).astype(np.float32)
    k, _ = _kern1d(sigma)
    for _ in range(iters):
        B = _conv_same(M, k)
        g = 2.0 * _conv_same(B - y, k) + mu * (1.0 - 2.0 * M)
        M = np.clip(M - step * lam * g, 0.0, 1.0)
    return M
