"""Projective geometry: rectification, sub-pixel refinement, structural scoring."""

from __future__ import annotations

import cv2
import numpy as np


def order_quad(q: np.ndarray) -> np.ndarray:
    q = np.asarray(q, np.float32).reshape(-1, 2)
    idx = int(np.argmin(q[:, 0] + q[:, 1]))
    tl = q[idx]
    rest = [q[i] for i in range(len(q)) if i != idx]
    rest.sort(key=lambda p: np.arctan2(p[1] - tl[1], p[0] - tl[0]))
    return np.array([tl] + rest, np.float32)


def valid_quad(q: np.ndarray) -> bool:
    q = np.asarray(q, np.float32)
    if q.shape != (4, 2) or not np.all(np.isfinite(q)):
        return False
    area = abs(float(cv2.contourArea(q.reshape(-1, 1, 2))))
    if area < 36.0:
        return False
    for i in range(4):
        for j in range(i + 1, 4):
            if np.linalg.norm(q[i] - q[j]) < 3.0:
                return False
    return True


def pull_transform(quad: np.ndarray, n: int, border: int = 4, ppu: int = 12):
    """Matrix that maps image pixels -> canonical module-space pixels."""
    if not valid_quad(quad):
        return None
    dst = np.array(
        [
            [border * ppu, border * ppu],
            [(border + n) * ppu, border * ppu],
            [(border + n) * ppu, (border + n) * ppu],
            [border * ppu, (border + n) * ppu],
        ],
        np.float32,
    )
    try:
        fwd = cv2.getPerspectiveTransform(dst, quad.astype(np.float32))
        return np.linalg.inv(fwd)  # image -> canonical (what warpPerspective pulls with)
    except (cv2.error, np.linalg.LinAlgError):
        return None


def _is_inverted(can: np.ndarray, n: int, border: int, ppu: int) -> bool:
    """Finders must be dark in the middle with a light ring at ~2 modules."""
    centers = [
        ((border + 3.5), (border + 3.5)),
        ((border + n - 3.5), (border + 3.5)),
        ((border + 3.5), (border + n - 3.5)),
    ]
    cores, rings = [], []
    for cx, cy in centers:
        x, y = int(cx * ppu), int(cy * ppu)
        cores.append(float(can[y, x]))
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            xx = int((cx + dx) * ppu)
            yy = int((cy + dy) * ppu)
            if 0 <= yy < can.shape[0] and 0 <= xx < can.shape[1]:
                rings.append(float(can[yy, xx]))
    if not rings:
        return False
    return np.mean(cores) > np.mean(rings)


def warp_canonical(img: np.ndarray, quad: np.ndarray, n: int, ppu: int = 12, border: int = 4):
    size = (n + 2 * border) * ppu
    fwd = pull_transform(quad, n, border, ppu)
    if fwd is None:
        return None
    can = cv2.warpPerspective(
        img, fwd, (size, size), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    if _is_inverted(can, n, border, ppu):
        can = 255 - can
    return can


def _template(kind: str, ppu: int) -> np.ndarray:
    if kind == "finder":
        m = np.full((9, 9), 255, np.uint8)
        m[1:8, 1:8] = 0
        m[2:7, 2:7] = 255
        m[3:6, 3:6] = 0
    else:
        m = np.full((7, 7), 255, np.uint8)
        m[1:6, 1:6] = 0
        m[2:5, 2:5] = 255
        m[3:4, 3:4] = 0
    return cv2.resize(m, None, fx=ppu, fy=ppu, interpolation=cv2.INTER_NEAREST)


def _find_center(
    can: np.ndarray, tpl: np.ndarray, ex: float, ey: float, ppu: int, search: float = 2.0
):
    half = tpl.shape[0] / 2.0
    R = half + search * ppu
    x0 = int(max(0, ex - R))
    y0 = int(max(0, ey - R))
    x1 = int(min(can.shape[1], ex + R))
    y1 = int(min(can.shape[0], ey + R))
    if x1 - x0 < tpl.shape[1] + 2 or y1 - y0 < tpl.shape[0] + 2:
        return None
    roi = can[y0:y1, x0:x1].astype(np.float32)
    t = tpl.astype(np.float32)
    res = cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)

    def sub(vals, i):
        if 0 < i < len(vals) - 1:
            left, mid, right = vals[i - 1], vals[i], vals[i + 1]
            den = left - 2 * mid + right
            if abs(den) > 1e-9:
                return float(np.clip((left - right) / (2 * den), -0.5, 0.5))
        return 0.0

    cx = x0 + loc[0] + half + sub(res[loc[1], :], loc[0])
    cy = y0 + loc[1] + half + sub(res[:, loc[0]], loc[1])
    return cx, cy, float(mx)


def refine(
    img: np.ndarray, quad: np.ndarray, n: int, ppu: int = 10, iters: int = 4, use_align: bool = True
) -> tuple[np.ndarray, float]:
    """Iteratively snap the three finder patterns (and alignment pattern) to
    their exact sub-pixel positions. Works by correcting the pull transform in
    canonical space, so no explicit corner parameterisation is needed."""
    border = 4
    fwd = pull_transform(quad, n, border, ppu)
    if fwd is None:
        return None, 0.0
    can = cv2.warpPerspective(
        img,
        fwd,
        ((n + 2 * border) * ppu,) * 2,
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    if _is_inverted(can, n, border, ppu):
        img = 255 - img
        can = 255 - can
    tpl_f = _template("finder", ppu)
    e_tl = np.array([(border + 3.5) * ppu, (border + 3.5) * ppu])
    e_tr = np.array([(border + n - 3.5) * ppu, (border + 3.5) * ppu])
    e_bl = np.array([(border + 3.5) * ppu, (border + n - 3.5) * ppu])
    scores = [0.0, 0.0, 0.0]

    for _ in range(iters):
        det = []
        ok = True
        for i, e in enumerate((e_tl, e_tr, e_bl)):
            c = _find_center(can, tpl_f, e[0], e[1], ppu)
            if c is None:
                ok = False
                break
            det.append([c[0], c[1]])
            scores[i] = c[2]
        if not ok:
            break
        det = np.array(det, np.float32)
        exp = np.array([e_tl, e_tr, e_bl], np.float32)
        G = cv2.getAffineTransform(det, exp)  # detected -> expected
        G = np.vstack([G, [0, 0, 1]])

        if use_align and n >= 25:
            tpl_a = _template("align", ppu)
            ea = np.array([(border + n - 6.5) * ppu, (border + n - 6.5) * ppu], np.float32)
            c = _find_center(can, tpl_a, ea[0], ea[1], ppu, search=1.6)
            if c is not None and c[2] > 0.45:
                G = cv2.getPerspectiveTransform(
                    np.vstack([det, [[c[0], c[1]]]]).astype(np.float32),
                    np.vstack([exp, [ea]]).astype(np.float32),
                )
        if abs(float(np.linalg.det(G[:2, :2]))) < 1e-6:
            break
        fwd = G @ fwd
        try:
            can = cv2.warpPerspective(
                img,
                fwd,
                ((n + 2 * border) * ppu,) * 2,
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_REPLICATE,
            )
        except cv2.error:
            break
        if np.abs(G - np.eye(3)).max() < 0.003:
            break
    return can, float(np.mean(scores))


def structure_score(can: np.ndarray, n: int, ppu: int = 10) -> float:
    border = 4
    # cheap finder check: correlation is already computed during refine; approximate here
    dark = 1.0 - can.astype(np.float32) / 255.0
    ts = 0.0
    cnt = 0
    for i in range(8, n - 8):
        c1 = dark[int((border + 6.5) * ppu), int((border + i + 0.5) * ppu)]
        c2 = dark[int((border + i + 0.5) * ppu), int((border + 6.5) * ppu)]
        e = 1.0 if i % 2 == 0 else 0.0
        ts += (c1 if e else 1 - c1) + (c2 if e else 1 - c2)
        cnt += 2
    ts = ts / max(cnt, 1)
    return ts
