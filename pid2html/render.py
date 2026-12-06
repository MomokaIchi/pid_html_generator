"""Render analyzed pages into self-contained SVG/HTML fragments."""
from __future__ import annotations

import html
import math
from typing import Any, Dict, Iterable, List, Optional


def esc(value: Any, attr: bool = False) -> str:
    text = "" if value is None else str(value)
    return html.escape(text, quote=attr)


def num(value: Any, default: str = "0") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if abs(number) < 0.0005:
        return "0"
    if abs(number - round(number)) < 0.0005:
        return str(int(round(number)))
    return f"{number:.3f}".rstrip("0").rstrip(".")


def _css_font_weight(value: int) -> str:
    if value >= 700:
        return "700"
    if value >= 600:
        return "600"
    return "400"


def _opacity(value: Any) -> Optional[str]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number >= 0.999:
        return None
    return num(max(0.0, min(1.0, number)))


def _text_attrs(run: Dict[str, Any], fill: Optional[str] = None) -> str:
    attrs = [
        f'x="{num(run.get("x"))}"',
        f'y="{num(run.get("y"))}"',
        f'font-size="{num(run.get("size"), "10")}"',
        f'font-family="{esc(run.get("font"), True)}"',
        f'font-weight="{_css_font_weight(int(run.get("weight") or 400))}"',
        f'fill="{esc(fill or run.get("color") or "#111111", True)}"',
    ]
    if run.get("italic"):
        attrs.append('font-style="italic"')
    angle = float(run.get("angle") or 0.0)
    if abs(angle) > 0.01:
        attrs.append(
            f'transform="rotate({num(angle)} {num(run.get("x"))} {num(run.get("y"))})"'
        )
    opacity = _opacity(run.get("alpha", 255) / 255 if run.get("alpha") is not None else 1)
    if opacity:
        attrs.append(f'opacity="{opacity}"')
    attrs.append('text-rendering="geometricPrecision"')
    attrs.append('xml:space="preserve"')
    return " ".join(attrs)


def _drawing_attrs(drawing: Dict[str, Any]) -> str:
    attrs = [
        f'd="{esc(drawing.get("d"), True)}"',
        f'fill="{esc(drawing.get("fill") or "none", True)}"',
        f'stroke="{esc(drawing.get("stroke") or "none", True)}"',
        f'stroke-width="{num(drawing.get("width"), "0.5")}"',
    ]
    if drawing.get("dash"):
        attrs.append(f'stroke-dasharray="{esc(drawing.get("dash"), True)}"')
    cap = int(drawing.get("cap") or 0)
    join = int(drawing.get("join") or 0)
    cap_map = {0: "butt", 1: "round", 2: "square"}
    join_map = {0: "miter", 1: "round", 2: "bevel"}
    attrs.append(f'stroke-linecap="{cap_map.get(cap, "butt")}"')
    attrs.append(f'stroke-linejoin="{join_map.get(join, "miter")}"')
    stroke_opacity = _opacity(drawing.get("strokeOpacity", 1))
    fill_opacity = _opacity(drawing.get("fillOpacity", 1))
    if stroke_opacity:
        attrs.append(f'stroke-opacity="{stroke_opacity}"')
    if fill_opacity:
        attrs.append(f'fill-opacity="{fill_opacity}"')
    return " ".join(attrs)


def _tag_markup(tag: Dict[str, Any], page_index: int) -> str:
    bbox = tag.get("bbox") or [0, 0, 0, 0]
    x, y, w, h = float(bbox[0]), float(bbox[1]), float(bbox[2]) - float(bbox[0]), float(bbox[3]) - float(bbox[1])
    pad = 2.0
    type_id = str(tag.get("typeId") or "unclassified")
    group_id = str(tag.get("groupId") or "unclassified")
    classes = f"tag tag-type-{type_id} tag-group-{group_id}"
    return (
        f'<g class="{esc(classes, True)}" data-tag-id="{esc(tag.get("id"), True)}" '
        f'data-page="{page_index}" data-tag-kind="{esc(tag.get("kind"), True)}" '
        f'data-type-id="{esc(type_id, True)}" data-group-id="{esc(group_id, True)}" '
        f'data-angle="{num(tag.get("angle"))}" role="button" tabindex="0" '
        f'aria-label="{esc(tag.get("tag"))} — {esc(tag.get("typeLabel"))}">'
        f'<rect class="tag-hit" x="{num(x - pad)}" y="{num(y - pad)}" width="{num(w + pad * 2)}" height="{num(h + pad * 2)}" rx="2"/>'
        f'<text class="tag-label" {_text_attrs(tag, fill=tag.get("textColor"))}>{esc(tag.get("tag"))}</text>'
        "</g>"
    )


def _ref_markup(ref: Dict[str, Any], width: float) -> str:
    target = int(ref.get("target") or 1)
    x = float(ref.get("x") or 0)
    y = float(ref.get("y") or 0)
    x = max(4.0, min(width - 26.0, x))
    label = f"→{target}"
    return (
        f'<g class="ref-chip" data-target="{target}" transform="translate({num(x)} {num(y)})" role="button" tabindex="0">'
        f'<title>{esc(f"ページ {target} へ移動")}</title>'
        f'<rect class="ref-chip-bg" x="0" y="-7" width="24" height="14" rx="7"/>'
        f'<text class="ref-chip-label" x="12" y="3.6" text-anchor="middle">{esc(label)}</text>'
        "</g>"
    )


def render_page_svg(render_page: Dict[str, Any], page_data: Dict[str, Any]) -> str:
    width = float(render_page.get("width") or 1)
    height = float(render_page.get("height") or 1)
    page_index = int(render_page.get("index") or 1)
    mode = render_page.get("mode") or "vector"

    parts: List[str] = []
    parts.append(f'<rect class="page-paper" x="0" y="0" width="{num(width)}" height="{num(height)}" fill="#ffffff"/>')

    # Background: raster for hybrid/scanned pages, vector images otherwise.
    bg_parts: List[str] = []
    background = render_page.get("background")
    if background:
        bg_parts.append(
            f'<image class="page-bg" href="{esc(background, True)}" x="0" y="0" width="{num(width)}" height="{num(height)}" preserveAspectRatio="none"/>'
        )
    for image in render_page.get("images", []):
        bbox = image.get("bbox") or [0, 0, 0, 0]
        bg_parts.append(
            '<image href="{}" x="{}" y="{}" width="{}" height="{}" preserveAspectRatio="none"/>'.format(
                esc(image.get("href"), True),
                num(bbox[0]), num(bbox[1]), num(float(bbox[2]) - float(bbox[0])), num(float(bbox[3]) - float(bbox[1])),
            )
        )
    if bg_parts:
        parts.append('<g class="layer-bg" pointer-events="none">' + "".join(bg_parts) + "</g>")

    # Vector line work.
    drawing_parts: List[str] = []
    for drawing in render_page.get("drawings", []):
        classes = "drawing"
        if drawing.get("pipeId"):
            classes += f" pipe-{drawing.get('layerId')}"
        drawing_parts.append(
            f'<path class="{esc(classes, True)}" {_drawing_attrs(drawing)}'
            + (f' data-pipe-id="{esc(drawing.get("pipeId"), True)}"' if drawing.get("pipeId") else "")
            + (f' data-layer-id="{esc(drawing.get("layerId"), True)}"' if drawing.get("layerId") else "")
            + "/>"
        )
    if drawing_parts:
        parts.append('<g class="layer-drawings" pointer-events="none">' + "".join(drawing_parts) + "</g>")

    # Invisible, generous hit paths for pipes.
    hit_parts: List[str] = []
    for hit in render_page.get("pipeHits", []):
        layer_id = hit.get("layerId") or "other"
        hit_parts.append(
            f'<path class="pipe-hit pipe-{esc(layer_id, True)}" data-pipe-id="{esc(hit.get("id"), True)}" '
            f'data-layer-id="{esc(layer_id, True)}" d="{esc(hit.get("d"), True)}" fill="none" '
            'stroke="rgba(0,0,0,0.001)" stroke-width="12" vector-effect="non-scaling-stroke" '
            'stroke-linecap="round" stroke-linejoin="round" pointer-events="stroke"/>'
        )
    parts.append('<g class="layer-pipe-hits">' + "".join(hit_parts) + "</g>")
    parts.append('<g class="layer-pipe-highlight" pointer-events="none"></g>')

    # Text layer (tag characters have been removed from these runs).
    text_parts: List[str] = []
    for run in render_page.get("textRuns", []):
        text_parts.append(f'<text {" ".join([_text_attrs(run)])}>{esc(run.get("text"))}</text>')
    parts.append('<g class="layer-text" pointer-events="none">' + "".join(text_parts) + "</g>")

    # Tags.
    tag_parts: List[str] = []
    for tag in render_page.get("tags", []):
        tag_parts.append(_tag_markup(tag, page_index))
    parts.append('<g class="layer-tags">' + "".join(tag_parts) + "</g>")
    parts.append('<g class="layer-tag-highlight" pointer-events="none"></g>')

    # Cross-page reference chips.
    ref_parts: List[str] = []
    for ref in render_page.get("refs", []):
        ref_parts.append(_ref_markup(ref, width))
    parts.append('<g class="layer-refs">' + "".join(ref_parts) + "</g>")
    parts.append('<g class="layer-notes"></g>')

    return (
        f'<template id="page-template-{page_index}" data-page="{page_index}" data-width="{num(width)}" data-height="{num(height)}">'
        f'<svg class="page-svg" viewBox="0 0 {num(width)} {num(height)}" width="{num(width)}" height="{num(height)}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Page {page_index}">'
        + "".join(parts)
        + "</svg></template>"
    )
