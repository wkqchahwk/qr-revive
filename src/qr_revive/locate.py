"""Locate QR candidates: OpenCV detectors + a custom blur-tolerant finder detector."""

from __future__ import annotations

import cv2
import numpy as np

from .geometry import order_quad
from .models import Seed


# --------------------------------------------------------------- custom finder
def _ratio_ok(r, tol=0.62) -> bool:
    t = float(sum(r))
    if t < 7:
        return False
    u = t / 7.0
    return (
        abs(r[0] - u) < tol * u + 1.6
        and abs(r[1] - u) < tol * u + 1.6
        and abs(r[2] - 3 * u) < 3 * tol * u + 2.5
        and abs(r[3] - u) < tol * u + 1.6
        and abs(r[4] - u) < tol * u + 1.6
    )


def _row_candidates(binary: np.ndarray, min_total: float):
    h, w = binary.shape
    out = []
    for y in range(h):
        row = binary[y]
        d = np.diff(np.concatenate(([0], row, [0])))
        starts = np.where(d != 0)[0]
        if len(starts) < 6:
            continue
        runs = np.diff(starts)
        vals = row[starts[:-1]]
        for k in range(len(runs) - 4):
            if vals[k] == 0:
                continue
            r = runs[k : k + 5]
            if r[2] < min_total * 0.35:
                continue
            if _ratio_ok(r):
                out.append(
                    (starts[k] + runs[k] + runs[k + 1] + runs[k + 2] / 2.0, y, float(sum(r)))
                )
    return out


_TPL9 = None


def _tpl9():
    global _TPL9
    if _TPL9 is None:
        m = np.full((9, 9), 255, np.uint8)
        m[1:8, 1:8] = 0
        m[2:7, 2:7] = 255
        m[3:6, 3:6] = 0
        _TPL9 = cv2.resize(m, (54, 54), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    return _TPL9


def _verify(up: np.ndarray, cx: float, cy: float, s: float) -> float:
    m = s / 7.0
    if m < 1.0:
        return 0.0
    d = int(round(9 * m))
    if d < 9 or d > 200:
        return 0.0
    patch = cv2.getRectSubPix(up, (d, d), (float(cx), float(cy)))
    if patch is None:
        return 0.0
    patch = cv2.resize(patch, (54, 54), interpolation=cv2.INTER_AREA).astype(np.float32)
    t = _tpl9()
    a = patch - patch.mean()
    b = t - t.mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum())) + 1e-6
    return float((a * b).sum() / den)


def _binarizers(up: np.ndarray):
    w = up.shape[1]
    outs = []
    for frac in (0.03, 0.055, 0.09):
        bs = max(15, int(frac * w) // 2 * 2 + 1)
        outs.append(
            cv2.adaptiveThreshold(
                up, 1, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, bs, 2
            )
        )
    _, otsu = cv2.threshold(up, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    outs.append(otsu)
    return outs


def find_finders(gray: np.ndarray, scale: float | None = None):
    """Return list of (x, y, module_px, correlation) in original coordinates."""
    h, w = gray.shape
    if scale is None:
        # downscale big photos: the finder detector is O(pixels) and a 12 MP
        # image would otherwise burn seconds per binarizer.
        scale = float(np.clip(640.0 / max(h, w), 0.25, 8.0))
    up = cv2.resize(
        gray,
        None,
        fx=scale,
        fy=scale,
        interpolation=(
            cv2.INTER_LANCZOS4 if scale > 1 else cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
        ),
    )
    if scale > 1:
        up = cv2.GaussianBlur(up, (0, 0), 0.6)
    cands = []
    for b in _binarizers(up):
        for cx, cy, s in _row_candidates(b, min_total=12):
            cands.append((cx, cy, s))
    if not cands:
        return []
    verified = []
    for cx, cy, s in cands:
        c = _verify(up, cx, cy, s)
        if c > 0.52:
            verified.append((cx, cy, s, c))
    if not verified:
        return []
    # greedy NMS, then average positions of nearby high-score candidates
    verified.sort(key=lambda t: -t[3])
    groups = []
    for cx, cy, s, c in verified:
        placed = False
        for g in groups:
            gx, gy, gs = g["x"], g["y"], g["s"]
            if np.hypot(cx - gx, cy - gy) < 0.55 * max(s, gs) and abs(s - gs) < 0.45 * max(s, gs):
                g["pts"].append((cx, cy, s, c))
                wsum = sum(p[3] for p in g["pts"])
                g["x"] = sum(p[0] * p[3] for p in g["pts"]) / wsum
                g["y"] = sum(p[1] * p[3] for p in g["pts"]) / wsum
                g["s"] = sum(p[2] * p[3] for p in g["pts"]) / wsum
                g["score"] = max(g["score"], c)
                g["support"] += 1
                placed = True
                break
        if not placed:
            groups.append(
                {"x": cx, "y": cy, "s": s, "pts": [(cx, cy, s, c)], "score": c, "support": 1}
            )
    groups = [g for g in groups if g["support"] >= 2 or g["score"] > 0.72]
    groups.sort(key=lambda g: -g["score"])
    return [(g["x"] / scale, g["y"] / scale, g["s"] / scale, g["score"]) for g in groups]


def _triple_score(p0, p1, p2, s0, s1, s2):
    l1 = np.linalg.norm(p1 - p0)
    l2 = np.linalg.norm(p2 - p0)
    if min(l1, l2) < 1:
        return 1e9
    ratio = abs(l1 - l2) / max(l1, l2)
    cos = abs(np.dot(p1 - p0, p2 - p0) / (l1 * l2))
    sz = (abs(s0 - s1) + abs(s0 - s2) + abs(s1 - s2)) / max(s0, s1, s2, 1e-6)
    return ratio + cos + 0.6 * sz


def finder_triples(finders, top=4, max_points=14):
    if len(finders) < 3:
        return []
    pts = finders[:max_points]
    results = []
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            for k in range(j + 1, len(pts)):
                idx = (i, j, k)
                p = np.array([[pts[t][0], pts[t][1]] for t in idx])
                s = np.array([pts[t][2] for t in idx])
                sc = np.array([pts[t][3] for t in idx])
                d = [
                    np.linalg.norm(p[1] - p[2]),
                    np.linalg.norm(p[0] - p[2]),
                    np.linalg.norm(p[0] - p[1]),
                ]
                li = int(np.argmax(d))
                a, b = [t for t in range(3) if t != li]
                p0, p1, p2 = p[li], p[a], p[b]
                q = _triple_score(p0, p1, p2, s[li], s[a], s[b])
                if q > 0.75:
                    continue
                cr = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
                if cr > 0:
                    tr, bl, s_tr, s_bl = p1, p2, s[a], s[b]
                else:
                    tr, bl, s_tr, s_bl = p2, p1, s[b], s[a]
                m = float((s[li] + s_tr + s_bl) / 3.0)
                total = q - 0.3 * float(sc.mean()) - 0.05 * np.log(m + 1)
                results.append((total, p0, tr, bl, m))
    results.sort(key=lambda r: r[0])
    # de-duplicate triples that share the same corners
    out = []
    for r in results:
        if all(np.linalg.norm(r[1] - o[1]) > 2 or np.linalg.norm(r[2] - o[2]) > 2 for o in out):
            out.append(r)
        if len(out) >= top:
            break
    return out


def quad_from_centers(tl, tr, bl, n: int):
    A = np.array([[3.5, 3.5, 1.0], [n - 3.5, 3.5, 1.0], [3.5, n - 3.5, 1.0]])
    B = np.array([tl, tr, bl], np.float64)
    M = np.linalg.solve(A, B)  # 3x2
    corners = np.array([[0, 0, 1.0], [n, 0, 1.0], [n, n, 1.0], [0, n, 1.0]]) @ M
    return corners.astype(np.float32)


# ------------------------------------------------------------------ cv2 seeds
def cv2_seeds(gray: np.ndarray):
    h, w = gray.shape
    # keep detection cheap on big photos
    dscale = min(1.0, 1400.0 / max(h, w))
    base = (
        gray
        if dscale >= 1.0
        else cv2.resize(gray, None, fx=dscale, fy=dscale, interpolation=cv2.INTER_AREA)
    )
    seeds = []
    seen = []

    def add(quad, tag):
        quad = order_quad(quad)
        if not np.all(np.isfinite(quad)):
            return
        c = quad.mean(0)
        for s in seen:
            if np.linalg.norm(c - s) < 0.02 * max(h, w) * dscale:
                return
        seen.append(c)
        seeds.append(Seed(quad=quad, source=tag))

    variants = [base]
    try:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        variants.append(clahe.apply(base))
        variants.append(255 - base)
    except Exception:
        pass

    for v in variants:
        for scale in (1.0, 2.5):
            img = cv2.resize(
                v,
                None,
                fx=scale,
                fy=scale,
                interpolation=cv2.INTER_LANCZOS4 if scale > 1 else cv2.INTER_LINEAR,
            )
            for name, det in (("cv2", cv2.QRCodeDetector()), ("aruco", cv2.QRCodeDetectorAruco())):
                try:
                    ok, pts = det.detect(img)
                except Exception:
                    continue
                if ok and pts is not None and len(pts.reshape(-1, 2)) == 4:
                    add(pts.reshape(-1, 2) / (scale * dscale), f"{name}x{scale:g}")
    return seeds


def locate(gray: np.ndarray) -> list[Seed]:
    seeds = cv2_seeds(gray)
    finders = find_finders(gray)
    for total, tl, tr, bl, m in finder_triples(finders):
        d = (np.linalg.norm(tr - tl) + np.linalg.norm(bl - tl)) / 2.0
        n_est = d / max(m, 1e-6) + 7.0
        # candidate versions whose implied module size is still plausible
        for n in _version_range(n_est, m, d):
            seeds.append(
                Seed(
                    quad=quad_from_centers(tl, tr, bl, n),
                    source="radial",
                    n_hint=float(n),
                    weight=1.0 + 0.1 * total,
                )
            )
    return seeds


def _version_range(n_est: float, m: float, dist: float, max_v: int = 25):
    lo = max(21, int(np.floor(n_est - 10)))
    hi = min(17 + 4 * max_v, int(np.ceil(n_est + 10)))
    lo = 21 + 4 * int(np.ceil((lo - 21) / 4.0))
    vals = list(range(lo, hi + 1, 4))
    if not vals:
        vals = [21]
    return vals
