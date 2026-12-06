"""Build a self-contained interactive HTML document."""
from __future__ import annotations

import html as html_lib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .render import render_page_svg


ASSET_DIR = Path(__file__).with_name("assets")
JS_ORDER = ("01_core.js", "02_viewer.js", "03_ui.js", "04_edit.js")


def load_asset(name: str) -> str:
    return (ASSET_DIR / name).read_text(encoding="utf-8")


def load_js() -> str:
    parts = []
    for name in JS_ORDER:
        parts.append(load_asset("js/" + name))
    return "\n".join(parts)


def make_doc_id(pdf_path: str | Path) -> str:
    import hashlib

    digest = hashlib.sha1()
    with Path(pdf_path).open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()[:16]


def default_edits() -> Dict[str, Any]:
    return {
        "version": 1,
        "tags": {"update": {}, "delete": [], "add": []},
        "notes": [],
        "pipes": {"memo": {}},
        "preferences": {},
    }


def load_edits(path: Optional[str | Path]) -> Dict[str, Any]:
    if not path:
        return default_edits()
    with Path(path).open("r", encoding="utf-8") as fh:
        parsed = json.load(fh)
    if not isinstance(parsed, dict):
        raise ValueError("edits file must contain a JSON object")
    base = default_edits()
    tags = parsed.get("tags") if isinstance(parsed.get("tags"), dict) else {}
    base["tags"]["update"] = tags.get("update") if isinstance(tags.get("update"), dict) else {}
    base["tags"]["delete"] = tags.get("delete") if isinstance(tags.get("delete"), list) else []
    base["tags"]["add"] = tags.get("add") if isinstance(tags.get("add"), list) else []
    base["notes"] = parsed.get("notes") if isinstance(parsed.get("notes"), list) else []
    pipes = parsed.get("pipes") if isinstance(parsed.get("pipes"), dict) else {}
    base["pipes"]["memo"] = pipes.get("memo") if isinstance(pipes.get("memo"), dict) else {}
    base["preferences"] = parsed.get("preferences") if isinstance(parsed.get("preferences"), dict) else {}
    if parsed.get("docId"):
        base["docId"] = parsed["docId"]
    return base


def build_html(data: Dict[str, Any], render_pages: List[Dict[str, Any]]) -> str:
    template = load_asset("viewer.html")
    css = load_asset("viewer.css")
    js = load_js()

    pages_html = "".join(
        render_page_svg(render_page, page_data)
        for render_page, page_data in zip(render_pages, data["pages"])
    )
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    title = html_lib.escape(str(data.get("meta", {}).get("title") or "P&ID"))
    html = template.replace("__TITLE__", title)
    html = html.replace("__CSS__", css)
    html = html.replace("__PAGES__", pages_html)
    html = html.replace("__DATA__", payload)
    html = html.replace("__JS__", js)
    return html


def write_output(output_path: str | Path, html: str) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8", newline="\n")
    return path
