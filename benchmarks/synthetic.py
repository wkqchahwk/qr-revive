"""Physically motivated synthetic degradation for QR benchmark cases.

A QR is rendered at 20 px/module, optically blurred at that resolution, then
area-downsampled to the target pixels-per-module. This keeps blur severity
meaningful: ``sigma_mod`` is the Gaussian sigma expressed in module widths.
"""

from __future__ import annotations

import cv2
import numpy as np
import qrcode
import zxingcpp

PAYLOADS: tuple[str, ...] = (
    "https://www.instagram.com/p/Cx7yQ2pLmn0/",
    "https://youtu.be/dQw4w9WgXcQ",
    "https://map.naver.com/p/entry/place/11598234",
    "https://github.com/opencv/opencv/releases/tag/5.0.0",
    "https://example.com/event/2026-autumn-festival?ref=poster",
    "https://www.youtube.com/watch?v=9bZkp7q19f0",
    "https://open.kakao.com/o/sR1xYz2e",
    "https://toss.im/_m/abc123",
    "https://namu.wiki/w/%ED%80%80%EB%A6%AC%EC%BD%94%EB%93%9C",
    "https://www.google.com/maps/@37.5665,126.9780,15z",
)


def render(url: str, border: int = 4, box: int = 20, ecc: int = qrcode.constants.ERROR_CORRECT_M):
    """Render a QR at ``box`` pixels/module and return (image, modules, version)."""
    qr = qrcode.QRCode(error_correction=ecc, box_size=box, border=border)
    qr.add_data(url)
    qr.make(fit=True)
    img = np.array(qr.make_image(fill_color="black", back_color="white").convert("L"))
    return img, qr.modules_count, qr.version


def degrade(
    img: np.ndarray,
    ppm: float,
    sigma_mod: float,
    angle: float = 2.5,
    jpeg: int = 55,
    noise: float = 1.5,
    seed: int = 0,
) -> np.ndarray:
    """Optical blur -> area downsample -> rotation -> sensor noise -> JPEG."""
    rng = np.random.default_rng(seed)
    h, w = img.shape
    scale = ppm / 20.0
    sigma = max(sigma_mod * 20.0, 1e-3)
    k = int(sigma * 4) * 2 + 1
    blurred = cv2.GaussianBlur(img.astype(np.float32), (k, k), sigma)
    tw, th = max(16, int(round(w * scale))), max(16, int(round(h * scale)))
    small = cv2.resize(blurred, (tw, th), interpolation=cv2.INTER_AREA)
    rot = cv2.getRotationMatrix2D((tw / 2, th / 2), angle, 1.0)
    small = cv2.warpAffine(small, rot, (tw, th), flags=cv2.INTER_LINEAR, borderValue=255)
    small = small + rng.normal(0, noise, small.shape)
    small = np.clip(small, 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg])
    return cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)


def stock_decode(img: np.ndarray) -> str | None:
    """Best-effort stock zxing decode used as the benchmark baseline."""
    try:
        r = zxingcpp.read_barcode(
            img,
            formats=zxingcpp.BarcodeFormat.QRCode,
            try_rotate=False,
            try_downscale=False,
            try_invert=True,
        )
        return r.text if r is not None and r.text else None
    except Exception:
        return None


def upscale_decode(img: np.ndarray) -> str | None:
    """Naive enhancement baseline: Lanczos upscale plus unsharp masking.

    This is the obvious first attempt for a blurry QR and serves as a second
    baseline next to the stock decoder.
    """
    for scale in (2, 3, 4):
        up = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
        for amount in (0.0, 1.0, 1.5):
            if amount:
                blurred = cv2.GaussianBlur(up, (0, 0), 1.2)
                candidate = cv2.addWeighted(up, 1.0 + amount, blurred, -amount, 0)
            else:
                candidate = up
            try:
                r = zxingcpp.read_barcode(
                    candidate,
                    formats=zxingcpp.BarcodeFormat.QRCode,
                    try_rotate=False,
                    try_downscale=False,
                    try_invert=True,
                )
            except Exception:
                continue
            if r is not None and r.text:
                return r.text
    return None
