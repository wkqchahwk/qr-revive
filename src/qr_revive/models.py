"""Small value objects shared by the pipeline, CLI and GUI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(slots=True)
class Seed:
    """A candidate QR quadrilateral in source-image coordinates."""

    quad: np.ndarray
    source: str
    n_hint: float | None = None  # estimated module count; treated as a hint only
    weight: float = 1.0


@dataclass(slots=True)
class Result:
    """Outcome of one recovery attempt."""

    text: str | None = None
    ok: bool = False
    elapsed: float = 0.0
    stage: str = ""
    version: int = 0
    modules: int = 0
    ecc: str = ""
    seed_source: str = ""
    attempts: int = 0
    quality: float = 0.0
    debug: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
