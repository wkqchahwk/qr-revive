"""Recover one QR payload from an image.

Usage: python examples/recover.py photo.jpg
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qr_revive import recover  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python examples/recover.py IMAGE", file=sys.stderr)
        return 2
    result = recover(argv[1], max_seconds=20)
    if not result.ok:
        print(
            f"not recovered ({result.elapsed:.1f}s, {result.attempts} candidates)", file=sys.stderr
        )
        return 1
    print(result.text)
    print(f"[{result.stage}; v{result.version}; ECC {result.ecc}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
