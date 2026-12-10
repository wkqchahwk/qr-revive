"""Clipboard image input (Windows screenshot -> QR recovery)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".gif"}


def grab_clipboard():
    """Return a grayscale image from the clipboard, or None.

    Accepts either a bitmap (Win+Shift+S screenshot, 'copy image') or a list of
    copied image files.
    """
    try:
        from PIL import Image, ImageGrab
    except Exception:
        return None
    try:
        data = ImageGrab.grabclipboard()
    except Exception:
        return None
    if data is None:
        return None
    if isinstance(data, Image.Image):
        arr = np.array(data.convert("RGB"))
        return cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    if isinstance(data, list):
        for p in data:
            path = Path(p)
            if path.suffix.lower() in IMAGE_EXTS and path.is_file():
                from .pipeline import load_gray

                try:
                    return load_gray(path)
                except Exception:
                    continue
    return None
