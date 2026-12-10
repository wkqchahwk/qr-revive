"""Run one benchmark case in a child process with a hard timeout.

Native image decoders and zxing are outside Python's control: a pathological
input can occasionally spin inside a C++ call. The benchmark must still finish,
so each case runs in a spawned process and is terminated if it exceeds the
budget. The library itself enforces a monotonic deadline inside its search; this
wrapper is a second line of defence for the harness.
"""

from __future__ import annotations

import multiprocessing as mp
import queue
import time
from typing import Any

import numpy as np


def _worker(img: np.ndarray, url: str, max_seconds: float, quick: bool, out) -> None:
    try:
        from benchmarks.synthetic import stock_decode, upscale_decode
        from qr_revive.pipeline import recover

        stock_text = stock_decode(img)
        upscale_text = upscale_decode(img)
        started = time.perf_counter()
        result = recover(img, max_seconds=max_seconds, quick=quick)
        elapsed = time.perf_counter() - started
        out.put(
            {
                "stock_text": stock_text,
                "upscale_text": upscale_text,
                "ok": bool(result.ok),
                "text": result.text,
                "stage": result.stage,
                "version": result.version,
                "modules": result.modules,
                "ecc": result.ecc,
                "seed_source": result.seed_source,
                "attempts": result.attempts,
                "seconds": round(elapsed, 3),
                "timeout": False,
            }
        )
    except Exception as exc:  # pragma: no cover - defensive harness path
        out.put(
            {
                "stock_text": None,
                "upscale_text": None,
                "ok": False,
                "text": None,
                "stage": f"error: {type(exc).__name__}",
                "version": 0,
                "modules": 0,
                "ecc": "",
                "seed_source": "",
                "attempts": 0,
                "seconds": 0.0,
                "timeout": False,
            }
        )


def run_case(
    img: np.ndarray, url: str, max_seconds: float, quick: bool = True, grace: float = 5.0
) -> dict[str, Any]:
    """Return a result dict for one case, or a timeout/error record."""
    ctx = mp.get_context("spawn")
    out: Any = ctx.Queue()
    proc = ctx.Process(target=_worker, args=(img, url, max_seconds, quick, out), daemon=True)
    proc.start()
    proc.join(timeout=max_seconds + grace)
    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=1.0)
        return {
            "stock_text": None,
            "upscale_text": None,
            "ok": False,
            "text": None,
            "stage": "timeout",
            "version": 0,
            "modules": 0,
            "ecc": "",
            "seed_source": "",
            "attempts": 0,
            "seconds": round(max_seconds + grace, 3),
            "timeout": True,
        }
    try:
        return out.get_nowait()
    except queue.Empty:
        return {
            "stock_text": None,
            "upscale_text": None,
            "ok": False,
            "text": None,
            "stage": "worker-exit",
            "version": 0,
            "modules": 0,
            "ecc": "",
            "seed_source": "",
            "attempts": 0,
            "seconds": round(max_seconds, 3),
            "timeout": False,
        }
