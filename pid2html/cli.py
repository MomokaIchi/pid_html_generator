"""Command line interface for the offline P&ID PDF to HTML converter."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .analyze import analyze_pdf
from .build import build_html, load_edits, make_doc_id, write_output
from .demo import ensure_demo_pdf
from .legend import load_legend, merge_detected_legend, parse_legend_page
from .pdf_extract import ExtractOptions, extract_pdf


_ROOT = Path(__file__).resolve().parent.parent
_DEMO_PDF = _ROOT / "sample" / "demo_pid.pdf"


def _parse_pages(value: Optional[str]) -> List[int]:
    if not value:
        return []
    pages: List[int] = []
    for part in str(value).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            pages.append(int(part))
        except ValueError:
            raise argparse.ArgumentTypeError(f"invalid page number: {part}")
    return pages


def _resolve_output(input_path: Path, output: Optional[str], demo: bool) -> Path:
    if output:
        path = Path(output)
        if path.suffix.lower() in {".html", ".htm"}:
            return path
        return path / "index.html"
    if demo:
        return _ROOT / "sample" / "demo_output" / "index.html"
    return input_path.with_name(input_path.stem + "_interactive") / "index.html"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pid2html",
        description="Convert a P&ID PDF into a fully offline, self-contained interactive HTML document.",
    )
    parser.add_argument("input", nargs="?", help="input PDF file")
    parser.add_argument("-o", "--output", help="output HTML file or output directory")
    parser.add_argument("--demo", action="store_true", help="build the synthetic demo PDF and convert it")
    parser.add_argument("--rebuild-demo", action="store_true", help="regenerate sample/demo_pid.pdf before converting")
    parser.add_argument("--title", help="override the document title")
    parser.add_argument("--legend", help="legend JSON file (default: ./legend.json if present, else built-in)")
    parser.add_argument("--legend-page", help="comma-separated 1-based page numbers to parse for legend prefixes")
    parser.add_argument("--edits", help="initial edits/comments JSON file")
    parser.add_argument("--mode", choices=["auto", "vector", "hybrid"], default="auto", help="rendering mode (default: auto)")
    parser.add_argument("--dpi", type=int, default=150, help="raster background DPI for hybrid/scanned pages (default: 150)")
    parser.add_argument("--ocr", action="store_true", help="run offline Tesseract OCR on pages without a text layer")
    parser.add_argument("--ocr-language", default="eng", help="Tesseract language code (default: eng)")
    parser.add_argument("--password", help="password for an encrypted PDF")
    parser.add_argument("--emit-json", action="store_true", help="also write data.json next to index.html")
    parser.add_argument("--quiet", action="store_true", help="only print the output path")
    parser.add_argument("--version", action="version", version="pid2html 1.0")
    return parser


def _display_path(path: Path) -> str:
    """Prefer a relative path in console output when the file is under cwd."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except (ValueError, OSError):
        return str(path)


def _configure_stdio() -> None:
    """Avoid crashes when the console cannot encode the output path (e.g. a
    Japanese project folder on an English Windows code page)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):  # pragma: no cover - non-standard stream
            pass


def main(argv: Optional[List[str]] = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.demo:
        input_path = _DEMO_PDF
        if args.rebuild_demo or not input_path.is_file():
            ensure_demo_pdf(input_path, rebuild=True)
    else:
        if not args.input:
            parser.error("input PDF is required (or use --demo)")
        input_path = Path(args.input)

    if not input_path.is_file():
        print(f"error: input PDF not found: {input_path}", file=sys.stderr)
        return 1
    if input_path.suffix.lower() != ".pdf":
        print(f"error: input file is not a PDF: {input_path}", file=sys.stderr)
        return 1

    output_path = _resolve_output(input_path, args.output, args.demo)
    legend = load_legend(args.legend)
    detected: List[Dict[str, str]] = []

    try:
        raw = extract_pdf(
            input_path,
            ExtractOptions(
                mode=args.mode,
                dpi=args.dpi,
                ocr=args.ocr,
                ocr_language=args.ocr_language,
                password=args.password,
            ),
        )
        legend_pages = _parse_pages(args.legend_page)
        if legend_pages:
            lines: List[Dict[str, Any]] = []
            for page_number in legend_pages:
                if 1 <= page_number <= len(raw.get("pages", [])):
                    lines.extend(raw["pages"][page_number - 1].get("text_lines", []))
            detected = parse_legend_page(lines)
            if detected:
                legend = merge_detected_legend(legend, detected)

        doc_id = make_doc_id(input_path)
        edits = load_edits(args.edits)
        if edits.get("docId") and edits["docId"] != doc_id:
            print("warning: the edits file was created for a different PDF (docId mismatch).", file=sys.stderr)

        result = analyze_pdf(raw, legend, doc_id, initial_edits=edits, title=args.title)
        html = build_html(result["data"], result["renderPages"])
        written = write_output(output_path, html)

        if args.emit_json:
            json_path = written.parent / "data.json"
            json_path.write_text(
                json.dumps(result["data"], ensure_ascii=False, indent=2),
                encoding="utf-8",
                newline="\n",
            )
        if detected:
            detected_path = written.parent / "legend.detected.json"
            detected_path.write_text(
                json.dumps({"version": 1, "equipment": detected}, ensure_ascii=False, indent=2),
                encoding="utf-8",
                newline="\n",
            )

        if not args.quiet:
            meta = result["data"]["meta"]
            size_mb = written.stat().st_size / (1024 * 1024)
            print(f"created: {_display_path(written)}")
            print(
                f"pages: {meta['pageCount']}  tags: {meta['tags']}  pipes: {meta['pipes']}  "
                f"hybrid pages: {meta.get('hybridPages', 0)}  size: {size_mb:.2f} MB"
            )
            if meta.get("ocrPages"):
                print(f"OCR pages: {meta['ocrPages']}")
            if detected:
                print(f"legend prefixes detected: {len(detected)} (legend.detected.json)")
        else:
            print(_display_path(written))
        return 0
    except Exception as exc:  # pragma: no cover - CLI friendly error path
        print(f"error: {exc}", file=sys.stderr)
        return 1
