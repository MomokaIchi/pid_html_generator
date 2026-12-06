"""Legend loading, merging and classification helpers."""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

_DEFAULT_PATH = Path(__file__).with_name("default_legend.json")


def _slug(text: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", str(text).strip().lower()).strip("-")
    if value:
        return value
    # Group names are often Japanese.  Keep a stable, CSS-safe identifier
    # instead of collapsing every non-ASCII group to "other".
    digest = hashlib.sha1(str(text).strip().encode("utf-8")).hexdigest()[:8]
    return "g-" + digest


def load_default_legend() -> Dict[str, Any]:
    with _DEFAULT_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_legend(path: Optional[str | Path] = None) -> Dict[str, Any]:
    """Load a legend file and merge it with the built-in defaults.

    User entries win over defaults.  This makes it possible to keep a small
    project-specific legend while still having sensible fallbacks for common
    P&ID prefixes.
    """
    default = load_default_legend()
    if path is None:
        candidate = Path.cwd() / "legend.json"
        if candidate.is_file():
            path = candidate
        else:
            return normalize_legend(default)

    with Path(path).open("r", encoding="utf-8") as fh:
        user = json.load(fh)
    if not isinstance(user, dict):
        raise ValueError("legend file must contain a JSON object")

    merged: Dict[str, Any] = {"version": 1, "equipment": [], "lines": []}
    user_equipment = user.get("equipment") or []
    user_lines = user.get("lines") or []
    if not isinstance(user_equipment, list) or not isinstance(user_lines, list):
        raise ValueError("legend.equipment and legend.lines must be arrays")

    user_prefixes = {str(e.get("prefix", "")).upper() for e in user_equipment}
    default_equipment = [e for e in default.get("equipment", []) if str(e.get("prefix", "")).upper() not in user_prefixes]
    merged["equipment"] = default_equipment + user_equipment

    user_line_ids = {str(e.get("id", "")) for e in user_lines}
    default_lines = [e for e in default.get("lines", []) if str(e.get("id", "")) not in user_line_ids]
    merged["lines"] = default_lines + user_lines
    if user.get("title"):
        merged["title"] = user["title"]
    return normalize_legend(merged)


def normalize_legend(legend: Dict[str, Any]) -> Dict[str, Any]:
    out = deepcopy(legend)
    out.setdefault("version", 1)
    equipment: List[Dict[str, Any]] = []
    seen_prefixes = set()
    for raw in out.get("equipment", []):
        if not isinstance(raw, dict):
            continue
        prefix = str(raw.get("prefix", "")).strip().upper()
        if not prefix or prefix in seen_prefixes:
            continue
        seen_prefixes.add(prefix)
        type_name = str(raw.get("type") or raw.get("label") or prefix).strip()
        label = str(raw.get("label") or type_name).strip()
        group = str(raw.get("group") or type_name).strip()
        entry = {
            "prefix": prefix,
            "type": type_name,
            "label": label,
            "typeId": str(raw.get("typeId") or _slug(type_name)),
            "group": group,
            "groupId": str(raw.get("groupId") or _slug(group)),
            "color": str(raw.get("color") or "#475569"),
            "description": str(raw.get("description") or ""),
        }
        equipment.append(entry)
    # Longest prefix must be tested first (TIC before TI, PSV before P).
    equipment.sort(key=lambda e: (-len(e["prefix"]), e["prefix"]))
    out["equipment"] = equipment

    lines: List[Dict[str, Any]] = []
    seen_lines = set()
    for raw in out.get("lines", []):
        if not isinstance(raw, dict):
            continue
        line_id = _slug(raw.get("id") or raw.get("label") or "line")
        if line_id in seen_lines:
            continue
        seen_lines.add(line_id)
        dash = str(raw.get("dash") or "any").lower()
        if dash not in {"solid", "dashed", "any"}:
            dash = "any"
        lines.append(
            {
                "id": line_id,
                "label": str(raw.get("label") or line_id),
                "color": str(raw.get("color") or "#6b7280"),
                "colorTolerance": int(raw.get("colorTolerance", 28)),
                "dash": dash,
                "minWidth": float(raw.get("minWidth", 0)),
                "maxWidth": float(raw.get("maxWidth", 1000)),
                "description": str(raw.get("description") or ""),
            }
        )
    out["lines"] = lines
    return out


def equipment_by_type(legend: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {e["typeId"]: e for e in legend.get("equipment", [])}


def classify_tag_prefix(prefix: str, legend: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    upper = (prefix or "").upper()
    if not upper:
        return None
    # Exact match: tag prefixes are short codes such as "P", "TIC" or "PSV".
    # A prefix like "DEMO" must not be captured by the single-letter "D"
    # (dryer) entry, so prefix abbreviations are not matched by startswith.
    for entry in legend.get("equipment", []):
        if upper == entry["prefix"]:
            return entry
    return None


def hex_to_rgb(value: str) -> Tuple[float, float, float]:
    return _hex_to_rgb(value)


def _hex_to_rgb(value: str) -> Tuple[float, float, float]:
    value = value.strip()
    if value.startswith("#"):
        value = value[1:]
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        return (0.0, 0.0, 0.0)
    try:
        return (
            int(value[0:2], 16) / 255.0,
            int(value[2:4], 16) / 255.0,
            int(value[4:6], 16) / 255.0,
        )
    except ValueError:
        return (0.0, 0.0, 0.0)


def rgb_to_hex(rgb: Sequence[float] | None) -> str:
    if not rgb:
        return "#000000"
    r, g, b = [max(0.0, min(1.0, float(v))) for v in rgb[:3]]
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def _color_distance(a: Sequence[float], b: Sequence[float]) -> float:
    return sum((float(a[i]) - float(b[i])) ** 2 for i in range(3)) ** 0.5


def classify_line(
    legend: Dict[str, Any],
    color: Sequence[float] | None,
    width: float,
    dashed: bool,
    closed: bool = False,
) -> Optional[Dict[str, Any]]:
    """Return the best matching line-layer entry for a PDF stroke."""
    if color is None:
        return None
    best: Optional[Dict[str, Any]] = None
    best_score = 1e9
    for entry in legend.get("lines", []):
        if entry["id"] == "other":
            continue
        if not (entry["minWidth"] <= width <= entry["maxWidth"]):
            continue
        if entry["dash"] == "solid" and dashed:
            continue
        if entry["dash"] == "dashed" and not dashed:
            continue
        target = _hex_to_rgb(entry["color"])
        distance = _color_distance(color, target) * 255.0
        tolerance = float(entry.get("colorTolerance", 28))
        if distance > tolerance:
            continue
        score = distance
        if entry["dash"] == "solid":
            score -= 2
        if closed:
            score += 40
        if score < best_score:
            best_score = score
            best = entry
    if best is not None:
        return best
    for entry in legend.get("lines", []):
        if entry["id"] == "other":
            return entry
    return None


def _merge_legend_rows(lines: Iterable[Dict[str, Any]]) -> List[str]:
    """Join text fragments that share a baseline, left to right.

    Legend tables usually place "PREFIX", "NAME" and "DESCRIPTION" in separate
    PDF text lines.  Merging by y-coordinate lets the text-only parser see a
    full visual row without any OCR or network service.
    """
    rows: List[Dict[str, Any]] = []
    for line in lines:
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        bbox = line.get("bbox")
        if not (isinstance(bbox, (list, tuple)) and len(bbox) >= 4):
            rows.append({"cy": None, "lines": [line]})
            continue
        try:
            cy = (float(bbox[1]) + float(bbox[3])) / 2.0
            height = max(1.0, float(bbox[3]) - float(bbox[1]))
        except (TypeError, ValueError):
            rows.append({"cy": None, "lines": [line]})
            continue
        target = None
        for row in rows:
            if row["cy"] is None:
                continue
            if abs(row["cy"] - cy) <= max(3.0, height * 0.55):
                target = row
                break
        if target is None:
            rows.append({"cy": cy, "lines": [line]})
        else:
            target["lines"].append(line)
            target["cy"] = (target["cy"] + cy) / 2.0
    merged: List[str] = []
    for row in rows:
        items = sorted(row["lines"], key=lambda item: float((item.get("bbox") or [0, 0, 0, 0])[0]))
        pieces = [str(item.get("text") or "").strip() for item in items]
        text = "  ".join(piece for piece in pieces if piece)
        if text:
            merged.append(text)
    return merged


def parse_legend_page(lines: Iterable[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Heuristically extract ``PREFIX  DESCRIPTION`` rows from a legend page.

    This intentionally works on the local text layer, not on OCR/AI.  It is
    best effort and its result is offered as an editable JSON file to the user.
    """
    pattern = re.compile(r"^\s*([A-Z]{1,4})(?:\s*[-–]\s*\d{1,5}[A-Z]?)?\s*[-:–]?\s{2,}([A-Za-z][^\n]{2,})$")
    found: Dict[str, Dict[str, str]] = {}
    source = list(lines)
    candidates = _merge_legend_rows(source)
    # Keep the original lines too, in case a producer already emits one
    # complete string per row without usable bounding boxes.
    candidates.extend(str(line.get("text") or "").strip() for line in source)
    for text in candidates:
        if not text or len(text) > 180:
            continue
        match = pattern.match(text)
        if not match:
            continue
        prefix = match.group(1).upper()
        description = re.sub(r"\s+", " ", match.group(2)).strip(" .:;")
        if not description:
            continue
        # Avoid obviously diagrammatic lines and page furniture.
        if re.match(r"^(?:SHEET|PAGE|DWG|DRAWING|REV|DATE|TITLE)\b", description, re.I):
            continue
        found.setdefault(prefix, {"prefix": prefix, "description": description})
    return list(found.values())


def merge_detected_legend(legend: Dict[str, Any], detected: List[Dict[str, str]]) -> Dict[str, Any]:
    out = deepcopy(legend)
    existing = {e["prefix"] for e in out.get("equipment", [])}
    for item in detected:
        prefix = item["prefix"].upper()
        if prefix in existing:
            continue
        description = item.get("description", "")
        out.setdefault("equipment", []).append(
            {
                "prefix": prefix,
                "type": f"Detected {prefix}",
                "label": description or prefix,
                "typeId": _slug(f"detected-{prefix}"),
                "group": "レジェンド検出",
                "groupId": "detected",
                "color": "#475569",
                "description": description,
            }
        )
        existing.add(prefix)
    return normalize_legend(out)
