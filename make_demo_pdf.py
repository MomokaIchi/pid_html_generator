#!/usr/bin/env python3
"""Create the synthetic demo P&ID PDF only (no HTML conversion).

    python make_demo_pdf.py
    python make_demo_pdf.py sample/demo_pid.pdf
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pid2html.demo import create_demo_pdf  # noqa: E402


def main(argv: list[str]) -> int:
    target = Path(argv[1]) if len(argv) > 1 else Path("sample") / "demo_pid.pdf"
    written = create_demo_pdf(target)
    print(f"created: {written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
