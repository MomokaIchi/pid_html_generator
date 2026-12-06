"""Turn raw PDF primitives into P&ID-aware tags, lines, text runs and refs."""
from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .legend import classify_line, classify_tag_prefix, hex_to_rgb, rgb_to_hex

TAG_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z]{1,4})(?:\s*[-–—]\s*|(?=\d))(\d{2,5})([A-Z]?(?:/[A-Z])?)(?![A-Za-z0-9])"
)
LINE_TAG_RE = re.compile(
    r"(?<![\d.])(\d{1,2}(?:\.\d+)?(?:/\d+)?)\s*[\"”″]?\s*[-–—]\s*([A-Z]{1,4})\s*[-–—]\s*([A-Z0-9]{1,10}(?:[-–—][A-Z0-9]+)*)(?![\dA-Z])"
)
PAGE_REF_RE = re.compile(r"\b(?:SHEET|PAGE|PG|DWG|DRAWING|SH)\s*(?:NO\.?|#)?\s*[:.\-]?\s*(\d{1,3})\b", re.I)
ARROW_REF_RE = re.compile(r"→\s*(\d{1,3})\b")

# Drawing-number / document-control prefixes that look like equipment tags
# (e.g. "DWG-001", "DEMO-001") but are not.  A legend entry with the same
# prefix always wins, so projects can still use these prefixes deliberately.
DOCUMENT_TAG_PREFIXES = {
    "DWG", "DRAW", "DOC", "DEMO", "PID", "PIDS", "ISO", "REV", "SHT",
    "SHEET", "SPEC", "PROJ", "CLIENT", "SCALE", "DATE",
}


def _font_family(font: str, flags: int) -> str:
    lower = (font or "").lower()
    if "courier" in lower or "mono" in lower or (flags & 8):
        return 'ui-monospace, "Cascadia Mono", "Courier New", monospace'
    if "times" in lower or "serif" in lower or "roman" in lower or (flags & 4):
        return 'Georgia, "Times New Roman", serif'
    return 'Arial, "Helvetica Neue", Helvetica, sans-serif'


def _font_weight(font: str, flags: int) -> int:
    lower = (font or "").lower()
    if (flags & 16) or "bold" in lower or "black" in lower or "heavy" in lower:
        return 700
    if "semibold" in lower or "demi" in lower:
        return 600
    return 400


def _is_italic(font: str, flags: int) -> bool:
    return bool((flags & 2) or "italic" in (font or "").lower() or "oblique" in (font or "").lower())


def _rect_union(rects: Iterable[Sequence[float]]) -> List[float]:
    rects = list(rects)
    if not rects:
        return [0, 0, 0, 0]
    return [
        min(float(r[0]) for r in rects),
        min(float(r[1]) for r in rects),
        max(float(r[2]) for r in rects),
        max(float(r[3]) for r in rects),
    ]


def _rect_distance(a: Sequence[float], b: Sequence[float]) -> float:
    dx = max(float(a[0]) - float(b[2]), float(b[0]) - float(a[2]), 0.0)
    dy = max(float(a[1]) - float(b[3]), float(b[1]) - float(a[3]), 0.0)
    return math.hypot(dx, dy)


def _stable_tag_id(page: int, tag: str, bbox: Sequence[float], used: set[str]) -> str:
    key = f"{page}|{tag}|{bbox[0]:.1f}|{bbox[1]:.1f}|{bbox[2]:.1f}|{bbox[3]:.1f}"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
    base = f"tg-{page}-{digest}"
    candidate = base
    counter = 2
    while candidate in used:
        candidate = f"{base}-{counter}"
        counter += 1
    used.add(candidate)
    return candidate


def _line_chars(line: Dict[str, Any]) -> List[Tuple[int, int, Dict[str, Any]]]:
    out: List[Tuple[int, int, Dict[str, Any]]] = []
    for si, span in enumerate(line.get("spans", [])):
        for ci, char in enumerate(span.get("chars", [])):
            out.append((si, ci, char))
    return out


def _ranges_overlap(a: Tuple[int, int], b: Tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _tag_from_range(
    page: int,
    line: Dict[str, Any],
    chars: List[Tuple[int, int, Dict[str, Any]]],
    start: int,
    end: int,
    text: str,
    kind: str,
    match: re.Match[str],
    legend: Dict[str, Any],
    used_ids: set[str],
) -> Optional[Dict[str, Any]]:
    if start < 0 or end <= start or end > len(chars):
        return None
    first_span = line["spans"][chars[start][0]]
    first_char = chars[start][2]
    bbox = _rect_union(char[2]["b"] for char in chars[start:end])
    prefix = (match.group(1) if match.lastindex and match.lastindex >= 1 else "").upper()
    x, y = first_char["o"]
    angle = float(line.get("angle") or 0.0)
    size = float(first_span.get("size") or 10.0)
    font = str(first_span.get("font") or "Helvetica")
    flags = int(first_span.get("flags") or 0)
    alpha = int(first_span.get("alpha") if first_span.get("alpha") is not None else 255)
    text_color = str(first_span.get("color") or "#111111") if alpha > 0 else "#111111"

    if kind == "pipe":
        entry = None
        type_id = "pipe"
        type_label = "配管"
        group = "配管"
        group_id = "pipe"
        color = "#0d9488"
        description = "配管ライン"
        try:
            prefix = str(match.group(2)).upper()
        except (IndexError, AttributeError):
            prefix = ""
    else:
        entry = classify_tag_prefix(prefix, legend)
        if entry:
            type_id = entry["typeId"]
            type_label = entry["label"]
            group = entry["group"]
            group_id = entry["groupId"]
            color = entry["color"]
            description = entry.get("description") or entry["type"]
        else:
            type_id = "unclassified"
            type_label = "未分類"
            group = "未分類"
            group_id = "unclassified"
            color = "#64748b"
            description = "レジェンドに一致するプレフィックスがありません"

    tag_id = _stable_tag_id(page, text, bbox, used_ids)
    out: Dict[str, Any] = {
        "id": tag_id,
        "page": page,
        "tag": text,
        "kind": kind,
        "prefix": prefix,
        "typeId": type_id,
        "typeLabel": type_label,
        "typeGroup": group,
        "groupId": group_id,
        "color": color,
        "description": description,
        "memo": "",
        "bbox": [round(float(v), 3) for v in bbox],
        "x": round(float(x), 3),
        "y": round(float(y), 3),
        "size": size,
        "font": _font_family(font, flags),
        "weight": _font_weight(font, flags),
        "italic": _is_italic(font, flags),
        "textColor": text_color,
        "angle": angle,
        "source": "auto",
        "spec": None,
        "pipeId": None,
        "layerId": None,
        "layerLabel": None,
    }
    if kind == "pipe":
        try:
            out["spec"] = {
                "size": match.group(1),
                "service": match.group(2),
                "number": match.group(3),
            }
        except (IndexError, AttributeError):
            out["spec"] = None
    return out


def _build_pipes(
    page: Dict[str, Any],
    legend: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], set[int]]:
    pipes: List[Dict[str, Any]] = []
    pipe_drawing_indexes: set[int] = set()
    for index, drawing in enumerate(page.get("drawings", [])):
        stroke = drawing.get("stroke")
        width = float(drawing.get("width") or 0.0)
        length = float(drawing.get("length") or 0.0)
        if not stroke or width <= 0 or length < 14.0:
            continue
        try:
            rgb = hex_to_rgb(stroke)
        except Exception:
            continue
        if min(rgb) > 0.94:
            continue
        bbox = drawing["bbox"]
        bw = max(0.0, float(bbox[2]) - float(bbox[0]))
        bh = max(0.0, float(bbox[3]) - float(bbox[1]))
        if drawing.get("closed") and bw > 10 and bh > 10:
            continue
        layer = classify_line(
            legend,
            rgb,
            width,
            bool(drawing.get("dashed")),
            bool(drawing.get("closed")),
        )
        if layer is None:
            continue
        pipe_id = f"pp-{page['index']}-{index}"
        pipe = {
            "id": pipe_id,
            "drawingIndex": index,
            "bbox": [round(float(v), 3) for v in bbox],
            "layerId": layer["id"],
            "layerLabel": layer["label"],
            "layerColor": layer["color"],
            "layerDescription": layer.get("description", ""),
            "width": width,
            "dash": drawing.get("dash"),
            "closed": bool(drawing.get("closed")),
        }
        pipes.append(pipe)
        pipe_drawing_indexes.add(index)
    return pipes, pipe_drawing_indexes


def _build_text_runs(
    line: Dict[str, Any],
    chars: List[Tuple[int, int, Dict[str, Any]]],
    covered: List[bool],
) -> List[Dict[str, Any]]:
    runs: List[Dict[str, Any]] = []
    global_index = 0
    for span_index, span in enumerate(line.get("spans", [])):
        alpha = int(span.get("alpha") if span.get("alpha") is not None else 255)
        current: List[Tuple[int, int, Dict[str, Any]]] = []
        for char_index, char in enumerate(span.get("chars", [])):
            is_covered = covered[global_index] if global_index < len(covered) else False
            if is_covered:
                if current:
                    runs.append(_make_run(line, span, current))
                    current = []
            else:
                current.append((span_index, char_index, char))
            global_index += 1
        if current:
            runs.append(_make_run(line, span, current))
    return [run for run in runs if run and run["text"].strip() and run.get("alpha", 255) > 0]


def _make_run(line: Dict[str, Any], span: Dict[str, Any], chars: List[Tuple[int, int, Dict[str, Any]]]) -> Dict[str, Any]:
    first = chars[0][2]
    text = "".join(char[2]["c"] for char in chars)
    bbox = _rect_union(char[2]["b"] for char in chars)
    flags = int(span.get("flags") or 0)
    font = str(span.get("font") or "Helvetica")
    x, y = first["o"]
    return {
        "text": text,
        "x": round(float(x), 3),
        "y": round(float(y), 3),
        "bbox": [round(float(v), 3) for v in bbox],
        "size": round(float(span.get("size") or 10.0), 3),
        "font": _font_family(font, flags),
        "weight": _font_weight(font, flags),
        "italic": _is_italic(font, flags),
        "color": str(span.get("color") or "#111111"),
        "angle": float(line.get("angle") or 0.0),
        "alpha": int(span.get("alpha") if span.get("alpha") is not None else 255),
    }


def _page_refs(
    page: Dict[str, Any],
    page_count: int,
    tag_ranges_by_line: Dict[int, List[Tuple[int, int]]],
) -> List[Dict[str, Any]]:
    refs: List[Dict[str, Any]] = []
    page_index = page["index"]
    for line_index, line in enumerate(page.get("text_lines", [])):
        chars = _line_chars(line)
        if not chars:
            continue
        text = "".join(ch[2]["c"] for ch in chars)
        tag_ranges = tag_ranges_by_line.get(line_index, [])
        candidates: List[Tuple[int, int, int, str]] = []
        for match in PAGE_REF_RE.finditer(text):
            try:
                target = int(match.group(1))
            except (TypeError, ValueError):
                continue
            candidates.append((match.start(), match.end(), target, match.group(0)))
        for match in ARROW_REF_RE.finditer(text):
            try:
                target = int(match.group(1))
            except (TypeError, ValueError):
                continue
            candidates.append((match.start(), match.end(), target, match.group(0)))
        for start, end, target, label in candidates:
            if not (1 <= target <= page_count) or target == page_index:
                continue
            if any(_ranges_overlap((start, end), r) for r in tag_ranges):
                continue
            bbox = _rect_union(ch[2]["b"] for ch in chars[start:end])
            ref = {
                "target": target,
                "text": label.strip(),
                "bbox": [round(float(v), 3) for v in bbox],
                "x": round(float(bbox[2]) + 3, 3),
                "y": round((float(bbox[1]) + float(bbox[3])) / 2, 3),
                "source": "text",
            }
            refs.append(ref)
    for link in page.get("links", []):
        target = int(link.get("target") or 0)
        if not (1 <= target <= page_count) or target == page_index:
            continue
        bbox = link["bbox"]
        center = ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
        duplicate = False
        for ref in refs:
            rb = ref["bbox"]
            rcenter = ((rb[0] + rb[2]) / 2, (rb[1] + rb[3]) / 2)
            if ref["target"] == target and math.dist(center, rcenter) < 24:
                duplicate = True
                break
        if duplicate:
            continue
        refs.append(
            {
                "target": target,
                "text": link.get("text") or f"P.{target}",
                "bbox": [round(float(v), 3) for v in bbox],
                "x": round(float(bbox[2]) + 3, 3),
                "y": round((float(bbox[1]) + float(bbox[3])) / 2, 3),
                "source": "link",
            }
        )
    # Deduplicate identical chips.
    unique: List[Dict[str, Any]] = []
    seen = set()
    for ref in refs:
        key = (ref["target"], round(ref["x"], 1), round(ref["y"], 1))
        if key in seen:
            continue
        seen.add(key)
        unique.append(ref)
    return unique


def analyze_pdf(
    raw: Dict[str, Any],
    legend: Dict[str, Any],
    doc_id: str,
    initial_edits: Optional[Dict[str, Any]] = None,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    pages_data: List[Dict[str, Any]] = []
    render_pages: List[Dict[str, Any]] = []
    page_count = int(raw.get("meta", {}).get("pageCount") or len(raw.get("pages", [])))

    for page in raw.get("pages", []):
        page_index = int(page["index"])
        pipes, pipe_indexes = _build_pipes(page, legend)
        used_ids: set[str] = set()
        tags: List[Dict[str, Any]] = []
        tag_ranges_by_line: Dict[int, List[Tuple[int, int]]] = {}
        covered_by_line: Dict[int, List[bool]] = {}

        for line_index, line in enumerate(page.get("text_lines", [])):
            chars = _line_chars(line)
            if not chars:
                continue
            text = "".join(ch[2]["c"] for ch in chars)
            covered = [False] * len(chars)
            ranges: List[Tuple[int, int]] = []
            line_tags: List[Tuple[int, int, re.Match[str]]] = []
            if text.strip():
                for match in LINE_TAG_RE.finditer(text):
                    line_tags.append((match.start(), match.end(), match))
                for start, end, match in line_tags:
                    if any(_ranges_overlap((start, end), existing) for existing in ranges):
                        continue
                    tag_text = re.sub(r"\s+", " ", match.group(0)).strip()
                    tag = _tag_from_range(page_index, line, chars, start, end, tag_text, "pipe", match, legend, used_ids)
                    if tag is not None:
                        tags.append(tag)
                        ranges.append((start, end))
                        for idx in range(start, end):
                            covered[idx] = True

                for match in TAG_RE.finditer(text):
                    start, end = match.start(), match.end()
                    if any(_ranges_overlap((start, end), existing) for existing in ranges):
                        continue
                    candidate_prefix = str(match.group(1) or "").upper()
                    if candidate_prefix in DOCUMENT_TAG_PREFIXES:
                        continue
                    tag_text = re.sub(r"\s+", " ", match.group(0)).strip()
                    tag = _tag_from_range(page_index, line, chars, start, end, tag_text, "equipment", match, legend, used_ids)
                    if tag is not None:
                        tags.append(tag)
                        ranges.append((start, end))
                        for idx in range(start, end):
                            covered[idx] = True
            tag_ranges_by_line[line_index] = ranges
            covered_by_line[line_index] = covered

        # Connect line tags to the nearest pipe and inherit its layer metadata.
        for tag in tags:
            if tag["kind"] != "pipe":
                continue
            best: Optional[Dict[str, Any]] = None
            best_distance = 1e9
            for pipe in pipes:
                distance = _rect_distance(tag["bbox"], pipe["bbox"])
                if distance < best_distance:
                    best_distance = distance
                    best = pipe
            if best is not None and best_distance <= 100:
                tag["pipeId"] = best["id"]
                tag["layerId"] = best["layerId"]
                tag["layerLabel"] = best["layerLabel"]
                tag["color"] = best["layerColor"]
                tag["description"] = best.get("layerDescription") or best["layerLabel"]
                spec = tag.get("spec") or {}
                bits = []
                if spec.get("service"):
                    bits.append(str(spec["service"]))
                if spec.get("number"):
                    bits.append(str(spec["number"]))
                tag["description"] = f"{best['layerLabel']}" + (f" / {'-'.join(bits)}" if bits else "")

        text_runs: List[Dict[str, Any]] = []
        for line_index, line in enumerate(page.get("text_lines", [])):
            chars = _line_chars(line)
            covered = covered_by_line.get(line_index, [False] * len(chars))
            text_runs.extend(_build_text_runs(line, chars, covered))

        refs = _page_refs(page, page_count, tag_ranges_by_line)

        drawings_render: List[Dict[str, Any]] = []
        for index, drawing in enumerate(page.get("drawings", [])):
            item = dict(drawing)
            item["pipeId"] = None
            item["layerId"] = None
            if index in pipe_indexes:
                pipe = next((p for p in pipes if p["drawingIndex"] == index), None)
                if pipe:
                    item["pipeId"] = pipe["id"]
                    item["layerId"] = pipe["layerId"]
            drawings_render.append(item)

        page_data = {
            "index": page_index,
            "width": page["width"],
            "height": page["height"],
            "mode": page.get("mode", "vector"),
            "ocr": bool(page.get("ocr")),
            "tags": tags,
            "pipes": [
                {
                    "id": p["id"],
                    "bbox": p["bbox"],
                    "layerId": p["layerId"],
                    "layerLabel": p["layerLabel"],
                    "layerColor": p["layerColor"],
                    "width": p["width"],
                    "dash": p["dash"],
                    "closed": p["closed"],
                }
                for p in pipes
            ],
            "refs": refs,
            "stats": {
                "tags": len(tags),
                "pipes": len(pipes),
                "textRuns": len(text_runs),
                "drawings": len(drawings_render),
                "images": len(page.get("images", [])),
            },
        }
        pages_data.append(page_data)
        render_pages.append(
            {
                "index": page_index,
                "width": page["width"],
                "height": page["height"],
                "mode": page.get("mode", "vector"),
                "background": page.get("background"),
                "images": page.get("images", []) if page.get("mode") != "hybrid" else [],
                "drawings": drawings_render if page.get("mode") != "hybrid" else [],
                "textRuns": text_runs if page.get("mode") != "hybrid" else [],
                "tags": tags,
                "refs": refs,
                "pipeHits": [
                    {
                        "id": p["id"],
                        "layerId": p["layerId"],
                        "d": page["drawings"][p["drawingIndex"]]["d"],
                    }
                    for p in pipes
                ],
            }
        )

    total_tags = sum(len(p["tags"]) for p in pages_data)
    total_pipes = sum(len(p["pipes"]) for p in pages_data)
    data = {
        "version": 1,
        "docId": doc_id,
        "meta": {
            "title": title or raw.get("meta", {}).get("title") or "P&ID",
            "source": raw.get("meta", {}).get("source") or "",
            "pageCount": page_count,
            "ocrPages": sum(1 for p in pages_data if p.get("ocr")),
            "hybridPages": sum(1 for p in pages_data if p.get("mode") == "hybrid"),
            "tags": total_tags,
            "pipes": total_pipes,
        },
        "legend": legend,
        "pages": pages_data,
        "initialEdits": initial_edits or {"version": 1, "tags": {"update": {}, "delete": [], "add": []}, "notes": [], "preferences": {}},
    }
    return {"data": data, "renderPages": render_pages}
