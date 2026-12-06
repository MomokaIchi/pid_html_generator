"""Offline PDF extraction with PyMuPDF.

Everything in this module runs locally.  No network calls are made and no
document content leaves the machine.
"""
from __future__ import annotations

import base64
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import pymupdf


@dataclass
class ExtractOptions:
    mode: str = "auto"  # auto | vector | hybrid
    dpi: int = 150
    ocr: bool = False
    ocr_language: str = "eng"
    password: Optional[str] = None
    max_image_bytes: int = 24 * 1024 * 1024


def _transform_point(point: Sequence[float], matrix: pymupdf.Matrix, offset: Tuple[float, float]) -> Tuple[float, float]:
    x, y = float(point[0]), float(point[1])
    tx = matrix.a * x + matrix.c * y + matrix.e - offset[0]
    ty = matrix.b * x + matrix.d * y + matrix.f - offset[1]
    return tx, ty


def _transform_rect(rect: pymupdf.Rect, matrix: pymupdf.Matrix, offset: Tuple[float, float]) -> Tuple[float, float, float, float]:
    pts = [
        _transform_point((rect.x0, rect.y0), matrix, offset),
        _transform_point((rect.x1, rect.y0), matrix, offset),
        _transform_point((rect.x1, rect.y1), matrix, offset),
        _transform_point((rect.x0, rect.y1), matrix, offset),
    ]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _transform_dir(direction: Sequence[float], matrix: pymupdf.Matrix) -> Tuple[float, float]:
    dx, dy = float(direction[0]), float(direction[1])
    vx = matrix.a * dx + matrix.c * dy
    vy = matrix.b * dx + matrix.d * dy
    length = math.hypot(vx, vy)
    if length < 1e-9:
        return 1.0, 0.0
    return vx / length, vy / length


def _int_color_to_hex(value: Any) -> str:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return "#111111"
    if number < 0:
        number = 0
    r = (number >> 16) & 0xFF
    g = (number >> 8) & 0xFF
    b = number & 0xFF
    return f"#{r:02x}{g:02x}{b:02x}"


def _float_color_to_hex(rgb: Optional[Sequence[float]]) -> Optional[str]:
    if rgb is None:
        return None
    r, g, b = [max(0.0, min(1.0, float(v))) for v in rgb[:3]]
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def _parse_dashes(value: Any) -> Tuple[Optional[str], bool]:
    if not value:
        return None, False
    text = str(value)
    match = re.search(r"\[(.*?)\]", text)
    if not match:
        return None, False
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", match.group(1))]
    numbers = [n for n in numbers if n > 0]
    if not numbers or sum(numbers) <= 0:
        return None, False
    return " ".join(f"{n:g}" for n in numbers), True


def _path_from_items(
    items: Iterable[Any],
    matrix: pymupdf.Matrix,
    offset: Tuple[float, float],
) -> Tuple[str, float, bool]:
    """Convert PyMuPDF drawing items into an SVG path and approximate length."""
    parts: List[str] = []
    length = 0.0
    closed = False

    def fmt(value: float) -> str:
        if abs(value) < 0.0005:
            return "0"
        return f"{value:.2f}".rstrip("0").rstrip(".")

    for item in items:
        if not item:
            continue
        kind = item[0]
        if kind == "l" and len(item) >= 3:
            p1 = _transform_point(item[1], matrix, offset)
            p2 = _transform_point(item[2], matrix, offset)
            parts.append(f"M{fmt(p1[0])} {fmt(p1[1])}L{fmt(p2[0])} {fmt(p2[1])}")
            length += math.dist(p1, p2)
        elif kind == "c" and len(item) >= 5:
            p1 = _transform_point(item[1], matrix, offset)
            p2 = _transform_point(item[2], matrix, offset)
            p3 = _transform_point(item[3], matrix, offset)
            p4 = _transform_point(item[4], matrix, offset)
            parts.append(
                "M{} {}C{} {} {} {} {} {}".format(
                    fmt(p1[0]), fmt(p1[1]), fmt(p2[0]), fmt(p2[1]),
                    fmt(p3[0]), fmt(p3[1]), fmt(p4[0]), fmt(p4[1]),
                )
            )
            length += math.dist(p1, p2) + math.dist(p2, p3) + math.dist(p3, p4)
        elif kind == "re" and len(item) >= 2:
            rect = item[1]
            p1 = _transform_point((rect.x0, rect.y0), matrix, offset)
            p2 = _transform_point((rect.x1, rect.y0), matrix, offset)
            p3 = _transform_point((rect.x1, rect.y1), matrix, offset)
            p4 = _transform_point((rect.x0, rect.y1), matrix, offset)
            parts.append(
                "M{} {}L{} {}L{} {}L{} {}Z".format(
                    fmt(p1[0]), fmt(p1[1]), fmt(p2[0]), fmt(p2[1]),
                    fmt(p3[0]), fmt(p3[1]), fmt(p4[0]), fmt(p4[1]),
                )
            )
            length += math.dist(p1, p2) + math.dist(p2, p3) + math.dist(p3, p4) + math.dist(p4, p1)
            closed = True
        elif kind == "qu" and len(item) >= 2:
            quad = item[1]
            try:
                pts = [quad.ul, quad.ur, quad.lr, quad.ll]
            except AttributeError:
                continue
            pp = [_transform_point(p, matrix, offset) for p in pts]
            parts.append(
                "M{} {}L{} {}L{} {}L{} {}Z".format(
                    fmt(pp[0][0]), fmt(pp[0][1]), fmt(pp[1][0]), fmt(pp[1][1]),
                    fmt(pp[2][0]), fmt(pp[2][1]), fmt(pp[3][0]), fmt(pp[3][1]),
                )
            )
            length += sum(math.dist(pp[i], pp[(i + 1) % 4]) for i in range(4))
            closed = True
    if not parts:
        return "", 0.0, closed
    return "".join(parts), length, closed


def _extract_text(
    page: pymupdf.Page,
    matrix: pymupdf.Matrix,
    offset: Tuple[float, float],
    textpage: Optional[pymupdf.TextPage] = None,
) -> List[Dict[str, Any]]:
    kwargs: Dict[str, Any] = {"flags": pymupdf.TEXTFLAGS_RAWDICT}
    if textpage is not None:
        kwargs["textpage"] = textpage
    try:
        raw = page.get_text("rawdict", **kwargs)
    except TypeError:
        raw = page.get_text("rawdict")
    except Exception:
        raw = {"blocks": []}

    lines_out: List[Dict[str, Any]] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            direction = _transform_dir(line.get("dir", (1.0, 0.0)), matrix)
            angle = math.degrees(math.atan2(direction[1], direction[0]))
            spans_out: List[Dict[str, Any]] = []
            for span in line.get("spans", []):
                chars: List[Dict[str, Any]] = []
                for char in span.get("chars", []):
                    text = char.get("c", "")
                    if not text:
                        continue
                    origin = char.get("origin")
                    bbox = char.get("bbox")
                    if origin is None or bbox is None:
                        continue
                    ox, oy = _transform_point(origin, matrix, offset)
                    cb = _transform_rect(pymupdf.Rect(bbox), matrix, offset)
                    chars.append({"c": text, "o": [round(ox, 3), round(oy, 3)], "b": [round(v, 3) for v in cb]})
                if not chars:
                    continue
                span_bbox = pymupdf.Rect(span.get("bbox", (0, 0, 0, 0)))
                sb = _transform_rect(span_bbox, matrix, offset)
                spans_out.append(
                    {
                        "font": span.get("font", "Helvetica"),
                        "size": round(float(span.get("size") or 10.0), 3),
                        "color": _int_color_to_hex(span.get("color", 0)),
                        "flags": int(span.get("flags") or 0),
                        "alpha": int(span.get("alpha") if span.get("alpha") is not None else 255),
                        "bbox": [round(v, 3) for v in sb],
                        "chars": chars,
                    }
                )
            if not spans_out:
                continue
            line_text = "".join(ch["c"] for span in spans_out for ch in span["chars"])
            if not line_text.strip():
                continue
            xs = [ch["b"][0] for span in spans_out for ch in span["chars"]] + [ch["b"][2] for span in spans_out for ch in span["chars"]]
            ys = [ch["b"][1] for span in spans_out for ch in span["chars"]] + [ch["b"][3] for span in spans_out for ch in span["chars"]]
            lines_out.append(
                {
                    "text": line_text,
                    "dir": [round(direction[0], 5), round(direction[1], 5)],
                    "angle": round(angle, 2),
                    "bbox": [min(xs), min(ys), max(xs), max(ys)],
                    "spans": spans_out,
                }
            )
    return lines_out


def _extract_drawings(
    page: pymupdf.Page,
    matrix: pymupdf.Matrix,
    offset: Tuple[float, float],
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        drawings = page.get_drawings()
    except Exception:
        return out
    for drawing in drawings:
        try:
            d, length, closed = _path_from_items(drawing.get("items", []), matrix, offset)
        except Exception:
            continue
        if not d:
            continue
        stroke = _float_color_to_hex(drawing.get("color"))
        fill = _float_color_to_hex(drawing.get("fill"))
        width = float(drawing.get("width") or 0.0)
        dasharray, dashed = _parse_dashes(drawing.get("dashes"))
        line_cap = drawing.get("lineCap")
        cap = line_cap[0] if isinstance(line_cap, (list, tuple)) and line_cap else 0
        rect = drawing.get("rect")
        bbox = _transform_rect(rect, matrix, offset) if rect is not None else (0, 0, 0, 0)
        if stroke is None and fill is None:
            continue
        if abs((bbox[2] - bbox[0]) * (bbox[3] - bbox[1])) < 0.01 and (bbox[2] - bbox[0]) < 0.01 and (bbox[3] - bbox[1]) < 0.01:
            continue
        out.append(
            {
                "d": d,
                "bbox": [round(v, 3) for v in bbox],
                "stroke": stroke,
                "fill": fill,
                "width": round(max(width, 0.0), 3),
                "dash": dasharray,
                "dashed": bool(dashed),
                "closed": bool(closed or drawing.get("closePath")),
                "length": round(length, 3),
                "cap": int(cap or 0),
                "join": int(drawing.get("lineJoin", 0) or 0),
                "strokeOpacity": float(drawing.get("stroke_opacity") if drawing.get("stroke_opacity") is not None else 1.0),
                "fillOpacity": float(drawing.get("fill_opacity") if drawing.get("fill_opacity") is not None else 1.0),
            }
        )
    return out


def _extract_images(
    doc: pymupdf.Document,
    page: pymupdf.Page,
    matrix: pymupdf.Matrix,
    offset: Tuple[float, float],
    max_bytes: int,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set[int] = set()
    try:
        infos = page.get_image_info(xrefs=True)
    except Exception:
        infos = []
    for info in infos:
        xref = int(info.get("xref") or 0)
        bbox = info.get("bbox")
        if xref <= 0 or bbox is None or xref in seen:
            continue
        seen.add(xref)
        try:
            extracted = doc.extract_image(xref)
        except Exception:
            extracted = None
        if not extracted or not extracted.get("image"):
            try:
                pix = pymupdf.Pixmap(doc, xref)
                if pix.alpha:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                image_bytes = pix.tobytes("png")
                ext = "png"
            except Exception:
                continue
        else:
            image_bytes = extracted["image"]
            ext = str(extracted.get("ext") or "png").lower()
            if ext in {"jpx", "jp2", "jb2", "jbig2"}:
                try:
                    pix = pymupdf.Pixmap(doc, xref)
                    if pix.alpha:
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    image_bytes = pix.tobytes("png")
                    ext = "png"
                except Exception:
                    continue
        if len(image_bytes) > max_bytes:
            continue
        mime = "image/jpeg" if ext in {"jpg", "jpeg"} else "image/png"
        data_uri = f"data:{mime};base64," + base64.b64encode(image_bytes).decode("ascii")
        tb = _transform_rect(pymupdf.Rect(bbox), matrix, offset)
        out.append(
            {
                "href": data_uri,
                "bbox": [round(v, 3) for v in tb],
                "width": int(info.get("width") or 0),
                "height": int(info.get("height") or 0),
            }
        )
    return out


def _extract_links(
    page: pymupdf.Page,
    matrix: pymupdf.Matrix,
    offset: Tuple[float, float],
    page_count: int,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        links = page.get_links()
    except Exception:
        return out
    for link in links:
        kind = link.get("kind")
        if kind != pymupdf.LINK_GOTO:
            continue
        target = link.get("page")
        if target is None:
            continue
        target_page = int(target) + 1
        if not (1 <= target_page <= page_count):
            continue
        rect = link.get("from")
        if rect is None:
            continue
        tb = _transform_rect(rect, matrix, offset)
        out.append({"target": target_page, "bbox": [round(v, 3) for v in tb], "text": f"P.{target_page}"})
    return out


def extract_pdf(path: str | Path, options: ExtractOptions) -> Dict[str, Any]:
    source = Path(path)
    doc = pymupdf.open(str(source))
    if doc.needs_pass:
        if not options.password:
            doc.close()
            raise ValueError("PDF is password protected. Use --password.")
        if not doc.authenticate(options.password):
            doc.close()
            raise ValueError("Could not unlock PDF with the supplied password.")

    page_count = doc.page_count
    pages: List[Dict[str, Any]] = []
    for index in range(page_count):
        page = doc.load_page(index)
        matrix = page.rotation_matrix
        offset = (page.rect.x0, page.rect.y0)
        width = round(page.rect.width, 3)
        height = round(page.rect.height, 3)

        textpage = None
        ocr_used = False
        if options.ocr:
            existing_text = page.get_text("text").strip()
            if len(existing_text) < 3:
                try:
                    textpage = page.get_textpage_ocr(language=options.ocr_language, dpi=200)
                    ocr_used = True
                except Exception as exc:  # pragma: no cover - depends on Tesseract install
                    raise RuntimeError(
                        "OCR was requested but Tesseract could not be started. "
                        "Install Tesseract and make sure it is on PATH, or omit --ocr."
                    ) from exc

        text_lines = _extract_text(page, matrix, offset, textpage)
        drawings = _extract_drawings(page, matrix, offset)
        images = _extract_images(doc, page, matrix, offset, options.max_image_bytes)
        links = _extract_links(page, matrix, offset, page_count)

        mode = options.mode
        if mode not in {"auto", "vector", "hybrid"}:
            mode = "auto"
        image_area = sum(max(0.0, img["bbox"][2] - img["bbox"][0]) * max(0.0, img["bbox"][3] - img["bbox"][1]) for img in images)
        page_area = max(1.0, width * height)
        full_page_image = image_area / page_area >= 0.55
        if mode == "auto":
            if full_page_image or (not text_lines and not drawings and images):
                mode = "hybrid"
            else:
                mode = "vector"

        background = None
        if mode == "hybrid":
            try:
                pix = page.get_pixmap(dpi=max(72, min(int(options.dpi), 400)), alpha=False)
                png = pix.tobytes("png")
                background = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
            except Exception:
                background = None

        pages.append(
            {
                "index": index + 1,
                "width": width,
                "height": height,
                "rotation": int(page.rotation),
                "mode": mode,
                "ocr": ocr_used,
                "text_lines": text_lines,
                "drawings": drawings,
                "images": images,
                "links": links,
                "background": background,
            }
        )

    meta = {
        "title": (doc.metadata or {}).get("title") or source.stem,
        "source": source.name,
        "pageCount": page_count,
        "pdfVersion": (doc.metadata or {}).get("format") or "",
    }
    doc.close()
    return {"meta": meta, "pages": pages}
