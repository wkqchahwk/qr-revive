"""Unicode-safe image IO (OpenCV's imread/imwrite fail on non-ASCII paths)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .safety import MAX_FILE_BYTES, MAX_PIXELS


def imread(path, flags=cv2.IMREAD_COLOR):
    p = Path(path)
    try:
        if p.stat().st_size > MAX_FILE_BYTES:
            return None
        data = np.fromfile(str(p), dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0 or data.size > MAX_FILE_BYTES:
        return None
    img = cv2.imdecode(data, flags)
    if img is not None and img.shape[0] * img.shape[1] > MAX_PIXELS:
        return None
    return img


def imwrite(path, img) -> bool:
    p = Path(path)
    ext = p.suffix if p.suffix else ".png"
    ok, buf = cv2.imencode(ext, img)
    if not ok:
        return False
    try:
        buf.tofile(str(p))
    except OSError:
        return False
    return True
