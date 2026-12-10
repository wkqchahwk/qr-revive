"""Rectification + blind-ish deconvolution + module sampling."""

from __future__ import annotations

import cv2
import numpy as np

from .qrmatrix import sample_matrix


def contrast_normalize(gray: np.ndarray, low=2.0, high=98.0) -> np.ndarray:
    g = gray.astype(np.float32)
    lo, hi = np.percentile(g, [low, high])
    if hi - lo < 1e-3:
        lo, hi = float(g.min()), float(g.max())
    if hi - lo < 1e-3:
        return np.zeros_like(g)
    return np.clip((g - lo) / (hi - lo), 0.0, 1.0)


def rl_deconvolve(img01: np.ndarray, sigma: float, iters: int = 20) -> np.ndarray:
    """Richardson-Lucy with a separable Gaussian PSF (sigma in canonical pixels)."""
    img = np.clip(img01.astype(np.float32), 1e-4, 1.0)
    if sigma <= 0.05:
        return img
    k = int(max(3, round(sigma * 4))) * 2 + 1
    g = cv2.getGaussianKernel(k, sigma).astype(np.float32).ravel()
    est = img.copy()
    for _ in range(iters):
        conv = cv2.sepFilter2D(est, -1, g, g, borderType=cv2.BORDER_REPLICATE)
        rel = img / np.maximum(conv, 1e-6)
        est *= cv2.sepFilter2D(rel, -1, g, g, borderType=cv2.BORDER_REPLICATE)
        est = np.clip(est, 0.0, 1.6)
        est = 0.85 * est + 0.15 * img
    return np.clip(est, 0.0, 1.0)


def unsharp(img01: np.ndarray, amount: float, sigma: float = 1.2) -> np.ndarray:
    blur = cv2.GaussianBlur(img01, (0, 0), sigma)
    return np.clip(img01 * (1 + amount) - blur * amount, 0, 1)


def sample_darkness(
    canon01: np.ndarray, n: int, border: int, ppu: int, frac: float = 0.5
) -> np.ndarray:
    d = 1.0 - canon01
    return sample_matrix(d, n, border, ppu, frac)


def threshold_bits(darkness: np.ndarray, mode: str = "otsu") -> np.ndarray:
    v = darkness
    if mode == "otsu":
        u8 = np.clip(v * 255, 0, 255).astype(np.uint8)
        t, _ = cv2.threshold(u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        thr = t / 255.0
    elif mode == "mean":
        thr = float(v.mean())
    else:
        thr = float(mode)
    return (v > thr).astype(np.uint8)


def confidence(darkness: np.ndarray) -> np.ndarray:
    """0 = maximally ambiguous module, 1 = clearly black or white."""
    return np.abs(darkness - 0.5) * 2.0
