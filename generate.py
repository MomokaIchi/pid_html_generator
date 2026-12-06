#!/usr/bin/env python3
"""Thin entrypoint for the offline P&ID PDF -> interactive HTML converter.

Examples
--------
    python generate.py my_drawing.pdf
    python generate.py my_drawing.pdf -o out/index.html --legend legend.json
    python generate.py --demo
    python generate.py --demo --rebuild-demo --emit-json
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pid2html.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
