"""Generate a fully synthetic demo P&ID PDF (no external test data needed)."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable, Tuple

import pymupdf

BLACK = (0.07, 0.09, 0.13)
BLUE = (0.11, 0.31, 0.85)
RED = (0.86, 0.15, 0.15)
GREEN = (0.08, 0.5, 0.27)
GRAY = (0.35, 0.39, 0.45)
WHITE = (1, 1, 1)


def _text(page: pymupdf.Page, x: float, y: float, value: str, size: float = 10, color=BLACK, bold: bool = False, rotate: float = 0):
    page.insert_text(
        (x, y), value, fontsize=size, fontname="hebo" if bold else "helv",
        color=color, rotate=rotate,
    )


def _center_text(page: pymupdf.Page, rect: pymupdf.Rect, value: str, size: float = 8, color=BLACK, bold: bool = False):
    page.insert_textbox(
        rect, value, fontsize=size, fontname="hebo" if bold else "helv",
        color=color, align=pymupdf.TEXT_ALIGN_CENTER,
    )


def _title_block(page: pymupdf.Page, width: float, height: float, sheet: int, total: int = 3):
    box = pymupdf.Rect(width - 440, height - 112, width - 20, height - 20)
    page.draw_rect(box, color=BLACK, width=1.1)
    page.draw_line((box.x0, box.y0 + 34), (box.x1, box.y0 + 34), color=BLACK, width=0.8)
    page.draw_line((box.x0, box.y0 + 66), (box.x1, box.y0 + 66), color=BLACK, width=0.8)
    page.draw_line((box.x0 + 300, box.y0 + 34), (box.x0 + 300, box.y1), color=BLACK, width=0.8)
    _text(page, box.x0 + 10, box.y0 + 20, "DEMO P&ID — CRUDE OIL SEPARATION TRAIN", 10, BLACK, True)
    _text(page, box.x0 + 10, box.y0 + 51, "CLIENT: OFFLINE DEMO", 7.5, GRAY)
    _text(page, box.x0 + 10, box.y0 + 84, "DWG: PID-DEMO-001", 7.5, GRAY)
    _text(page, box.x0 + 310, box.y0 + 18, f"SHEET {sheet}", 9, BLACK, True)
    _text(page, box.x0 + 310, box.y0 + 30, f"OF {total}", 7, GRAY)
    _text(page, box.x0 + 310, box.y0 + 51, "REV: 0", 7.5, GRAY)
    _text(page, box.x0 + 310, box.y0 + 84, "SCALE: NTS", 7.5, GRAY)


def _page_frame(page: pymupdf.Page, width: float, height: float, sheet: int, subtitle: str):
    page.draw_rect(pymupdf.Rect(20, 20, width - 20, height - 20), color=BLACK, width=1.2)
    _text(page, 36, 52, subtitle, 13, BLACK, True)
    _text(page, 36, 68, "SYNTHETIC DEMO DATA — NOT FOR CONSTRUCTION", 7.5, GRAY)
    _title_block(page, width, height, sheet)


def _vessel(page: pymupdf.Page, x: float, y: float, w: float, h: float, tag: str, subtitle: str):
    body = pymupdf.Rect(x, y + 25, x + w, y + h - 25)
    page.draw_rect(body, color=BLACK, width=1.6)
    page.draw_oval(pymupdf.Rect(x, y, x + w, y + 50), color=BLACK, width=1.6)
    page.draw_oval(pymupdf.Rect(x, y + h - 50, x + w, y + h), color=BLACK, width=1.6)
    page.draw_line((x, y + h - 50), (x, y + h - 50), color=BLACK, width=1.6)
    page.draw_line((x + w, y + h - 50), (x + w, y + h - 50), color=BLACK, width=1.6)
    # mist eliminator / internals
    page.draw_line((x + 14, y + 80), (x + w - 14, y + 80), color=GRAY, width=0.7, dashes="[3 3] 0")
    page.draw_line((x + 14, y + 100), (x + w - 14, y + 100), color=GRAY, width=0.7, dashes="[3 3] 0")
    page.draw_line((x + w * 0.5, y + 110), (x + w * 0.5, y + h - 30), color=GRAY, width=0.5, dashes="[2 4] 0")
    _text(page, x + 8, y - 10, tag, 12, BLACK, True)
    _text(page, x + 8, y - 1, subtitle, 7, GRAY)


def _pump(page: pymupdf.Page, cx: float, cy: float, tag: str, subtitle: str = "CENTRIFUGAL PUMP"):
    page.draw_circle((cx, cy), 38, color=BLACK, width=1.7)
    page.draw_line((cx - 26, cy - 26), (cx + 26, cy + 26), color=BLACK, width=1.1)
    page.draw_line((cx - 26, cy + 26), (cx + 26, cy - 26), color=BLACK, width=1.1)
    page.draw_circle((cx, cy), 12, color=BLACK, width=1.0)
    page.draw_line((cx - 46, cy + 38), (cx + 46, cy + 38), color=BLACK, width=2)
    _text(page, cx - 18, cy - 52, tag, 11, BLACK, True)
    _text(page, cx - 34, cy - 42, subtitle, 6.5, GRAY)


def _exchanger(page: pymupdf.Page, cx: float, cy: float, tag: str, subtitle: str = "HEAT EXCHANGER"):
    page.draw_circle((cx, cy), 55, color=BLACK, width=1.6)
    page.draw_line((cx - 55, cy), (cx + 55, cy), color=BLACK, width=0.8)
    # U tube
    page.draw_line((cx - 42, cy - 20), (cx + 12, cy - 20), color=BLACK, width=1.1)
    page.draw_line((cx - 42, cy + 20), (cx + 12, cy + 20), color=BLACK, width=1.1)
    page.draw_line((cx - 42, cy - 20), (cx - 42, cy + 20), color=BLACK, width=1.1)
    page.draw_bezier(
        pymupdf.Point(cx + 12, cy - 20), pymupdf.Point(cx + 34, cy - 20),
        pymupdf.Point(cx + 34, cy + 20), pymupdf.Point(cx + 12, cy + 20),
        color=BLACK, width=1.1,
    )
    _text(page, cx - 22, cy - 70, tag, 11, BLACK, True)
    _text(page, cx - 44, cy - 60, subtitle, 6.5, GRAY)


def _column(page: pymupdf.Page, x: float, y: float, w: float, h: float, tag: str):
    page.draw_rect(pymupdf.Rect(x, y + 30, x + w, y + h - 30), color=BLACK, width=1.7)
    page.draw_oval(pymupdf.Rect(x, y, x + w, y + 60), color=BLACK, width=1.7)
    page.draw_oval(pymupdf.Rect(x, y + h - 60, x + w, y + h), color=BLACK, width=1.7)
    for i in range(7):
        yy = y + 75 + i * (h - 150) / 6
        page.draw_line((x + 10, yy), (x + w - 10, yy), color=GRAY, width=0.7, dashes="[6 3] 0")
    _text(page, x + 12, y - 10, tag, 12, BLACK, True)
    _text(page, x + 12, y - 1, "STABILIZER COLUMN", 7, GRAY)


def _valve(page: pymupdf.Page, cx: float, cy: float, tag: str, actuator: bool = True):
    size = 19
    page.draw_line((cx - size, cy - size * 0.72), (cx + size, cy + size * 0.72), color=BLACK, width=1.4)
    page.draw_line((cx - size, cy + size * 0.72), (cx + size, cy - size * 0.72), color=BLACK, width=1.4)
    page.draw_line((cx - size, cy - size * 0.72), (cx - size, cy + size * 0.72), color=BLACK, width=1.2)
    page.draw_line((cx + size, cy - size * 0.72), (cx + size, cy + size * 0.72), color=BLACK, width=1.2)
    if actuator:
        page.draw_line((cx, cy - size * 0.72), (cx, cy - 30), color=BLACK, width=1.2)
        page.draw_circle((cx, cy - 38), 9, color=BLACK, width=1.2)
    _text(page, cx - 22, cy - 49, tag, 8.5, BLACK, True)


def _instrument(page: pymupdf.Page, cx: float, cy: float, tag: str):
    page.draw_circle((cx, cy), 19, color=BLACK, width=1.2)
    page.draw_line((cx - 19, cy), (cx + 19, cy), color=BLACK, width=0.5)
    _text(page, cx - 16.5, cy + 2.5, tag, 6.6, BLACK, True)


def _line_label(page: pymupdf.Page, x: float, y: float, value: str, color=BLACK, rotate: float = 0):
    _text(page, x, y, value, 7.5, color, False, rotate)


def _offpage(page: pymupdf.Page, x: float, y: float, value: str, subtitle: str, flip: bool = False):
    sign = -1 if flip else 1
    pts = [
        (x, y - 18), (x + sign * 46, y - 18), (x + sign * 62, y),
        (x + sign * 46, y + 18), (x, y + 18), (x, y - 18),
    ]
    page.draw_polyline(pts, color=BLACK, width=1.2)
    _text(page, x + (8 if not flip else -58), y - 2, value, 7, BLACK, True)
    _text(page, x + (8 if not flip else -58), y + 9, subtitle, 6, GRAY)


def _build_sheet1(page: pymupdf.Page, width: float, height: float):
    _page_frame(page, width, height, 1, "SHEET 1 — SEPARATION & FEED SYSTEM")
    _vessel(page, 140, 190, 150, 250, "V-201", "HP SEPARATOR")
    _pump(page, 430, 530, "P-101A")
    _exchanger(page, 700, 330, "E-301", "FEED / EFFLUENT EXCHANGER")
    _column(page, 980, 175, 92, 350, "K-401")
    _valve(page, 884, 330, "FV-1001")
    _instrument(page, 760, 205, "TIC-1001")
    _instrument(page, 545, 430, "FI-1002")
    _instrument(page, 310, 445, "LIC-1003")
    _instrument(page, 845, 255, "PSV-2001")

    # Process line (thick black) — vessel to pump, pump to exchanger, exchanger to column.
    page.draw_line((215, 440), (215, 500), color=BLACK, width=2.4)
    page.draw_line((215, 500), (392, 500), color=BLACK, width=2.4)
    page.draw_line((392, 500), (392, 530), color=BLACK, width=2.4)
    page.draw_line((468, 530), (560, 530), color=BLACK, width=2.4)
    page.draw_line((560, 530), (560, 365), color=BLACK, width=2.4)
    page.draw_line((560, 365), (658, 365), color=BLACK, width=2.4)
    page.draw_line((755, 330), (884, 330), color=BLACK, width=2.4)
    page.draw_line((903, 330), (980, 330), color=BLACK, width=2.4)
    page.draw_line((1026, 525), (1120, 525), color=BLACK, width=2.4)
    page.draw_line((1120, 525), (1120, 500), color=BLACK, width=2.4)

    # Utility water (blue) and steam (red).
    page.draw_line((700, 690), (700, 385), color=BLUE, width=1.2)
    page.draw_line((600, 650), (700, 650), color=BLUE, width=1.2)
    page.draw_line((700, 650), (700, 690), color=BLUE, width=1.2)
    page.draw_line((960, 210), (960, 330), color=RED, width=1.2)
    page.draw_line((960, 330), (980, 330), color=RED, width=1.2)

    # Signal lines (dashed).
    page.draw_line((760, 224), (760, 300), color=BLACK, width=0.7, dashes="[4 3] 0")
    page.draw_line((760, 300), (884, 340), color=BLACK, width=0.7, dashes="[4 3] 0")
    page.draw_line((545, 449), (545, 505), color=BLACK, width=0.7, dashes="[4 3] 0")
    page.draw_line((310, 464), (310, 480), color=BLACK, width=0.7, dashes="[4 3] 0")
    page.draw_line((845, 274), (845, 330), color=BLACK, width=0.7, dashes="[4 3] 0")

    _line_label(page, 286, 492, '6"-P-101-A1A')
    _line_label(page, 572, 475, '6"-P-101-A1A')
    _line_label(page, 720, 620, '4"-CWS-1001-A1A', BLUE, 90)
    _line_label(page, 968, 285, '3"-LS-1002-A1A', RED, 90)
    _line_label(page, 782, 285, '1"-EL-1001-A1A')

    _offpage(page, 1120, 500, "TO SHEET 2", "PROCESS CONTINUATION")
    _text(page, 470, 720, "SAMPLE P&ID FOR OFFLINE TESTING — ALL TAGS ARE SYNTHETIC", 7, GRAY)


def _build_sheet2(page: pymupdf.Page, width: float, height: float):
    _page_frame(page, width, height, 2, "SHEET 2 — POLISHING & UTILITY SYSTEM")
    _vessel(page, 170, 220, 130, 220, "V-202", "LP SEPARATOR")
    _pump(page, 440, 545, "P-102")
    _exchanger(page, 730, 360, "E-302", "PRODUCT COOLER")
    _valve(page, 920, 360, "LV-2001")
    _instrument(page, 600, 255, "LIC-2002")
    _instrument(page, 780, 460, "TI-2003")
    _instrument(page, 950, 285, "PSV-2002")

    page.draw_line((235, 440), (235, 510), color=BLACK, width=2.2)
    page.draw_line((235, 510), (402, 510), color=BLACK, width=2.2)
    page.draw_line((402, 510), (402, 545), color=BLACK, width=2.2)
    page.draw_line((478, 545), (600, 545), color=BLACK, width=2.2)
    page.draw_line((600, 545), (600, 360), color=BLACK, width=2.2)
    page.draw_line((600, 360), (675, 360), color=BLACK, width=2.2)
    page.draw_line((785, 360), (920, 360), color=BLACK, width=2.2)
    page.draw_line((939, 360), (1010, 360), color=BLACK, width=2.2)

    page.draw_line((730, 690), (730, 415), color=BLUE, width=1.2)
    page.draw_line((540, 640), (730, 640), color=BLUE, width=1.2)
    page.draw_line((730, 640), (730, 690), color=BLUE, width=1.2)
    page.draw_line((600, 274), (600, 360), color=BLACK, width=0.7, dashes="[4 3] 0")
    page.draw_line((780, 479), (780, 545), color=BLACK, width=0.7, dashes="[4 3] 0")
    page.draw_line((950, 304), (950, 360), color=BLACK, width=0.7, dashes="[4 3] 0")

    _line_label(page, 305, 502, '4"-P-102-A1A')
    _line_label(page, 612, 520, '4"-P-102-A1A')
    _line_label(page, 748, 600, '3"-CWS-2002-A1A', BLUE, 90)
    _line_label(page, 622, 315, '1"-EL-2002-A1A')
    _offpage(page, 80, 520, "FROM P-101A", "SHEET 1 — SEE REFERENCE", flip=True)
    _text(page, 470, 720, "SAMPLE P&ID FOR OFFLINE TESTING — ALL TAGS ARE SYNTHETIC", 7, GRAY)


def _build_sheet3(page: pymupdf.Page, width: float, height: float):
    _page_frame(page, width, height, 3, "SHEET 3 — LEGEND & SYMBOLS")
    x0, x1 = 90, width - 90
    y0 = 120
    columns = [x0, x0 + 190, x0 + 390, x1]
    rows = [
        ("P", "PUMP", "CENTRIFUGAL / POSITIVE DISPLACEMENT"),
        ("V", "VESSEL", "PRESSURE VESSEL / SEPARATOR"),
        ("E", "HEAT EXCHANGER", "SHELL & TUBE / PLATE TYPE"),
        ("K", "COLUMN", "DISTILLATION / ABSORPTION TOWER"),
        ("TIC", "TEMPERATURE INDICATOR CONTROLLER", "INSTRUMENT BUBBLE"),
        ("LIC", "LEVEL INDICATOR CONTROLLER", "INSTRUMENT BUBBLE"),
        ("FV", "FLOW CONTROL VALVE", "CONTROL VALVE"),
        ("PSV", "PRESSURE SAFETY VALVE", "SAFETY / RELIEF"),
        ("ZR", "POSITION RECORDER", "VALVE POSITION RECORDER"),
        ("PROCESS LINE", "SOLID THICK LINE", "MAIN PROCESS FLOW"),
        ("UTILITY WATER", "BLUE LINE", "COOLING WATER / SERVICE WATER"),
        ("SIGNAL LINE", "DASHED LINE", "INSTRUMENT SIGNAL"),
    ]
    page.draw_rect(pymupdf.Rect(x0, y0, x1, y0 + 40 + len(rows) * 34), color=BLACK, width=1.1)
    for x in columns[1:-1]:
        page.draw_line((x, y0), (x, y0 + 40 + len(rows) * 34), color=GRAY, width=0.6)
    page.draw_line((x0, y0 + 34), (x1, y0 + 34), color=BLACK, width=0.8)
    headers = [("SYMBOL / PREFIX", columns[0] + 8), ("ITEM", columns[1] + 8), ("DESCRIPTION", columns[2] + 8)]
    for text, xx in headers:
        _text(page, xx, y0 + 23, text, 9, BLACK, True)
    for index, (prefix, item, description) in enumerate(rows):
        yy = y0 + 58 + index * 34
        if index:
            page.draw_line((x0, yy - 16), (x1, yy - 16), color=(0.82, 0.85, 0.9), width=0.5)
        _text(page, columns[0] + 8, yy, prefix, 9, BLACK, True)
        _text(page, columns[1] + 8, yy, item, 8.2, BLACK)
        _text(page, columns[2] + 8, yy, description, 8.2, GRAY)
    # Symbol samples.
    sample_y = y0 + 40 + len(rows) * 34 + 70
    _text(page, x0, sample_y - 24, "SYMBOL SAMPLES", 10, BLACK, True)
    _pump(page, 180, sample_y + 50, "P-XXX", "PUMP")
    _exchanger(page, 360, sample_y + 50, "E-XXX", "EXCHANGER")
    _instrument(page, 500, sample_y + 50, "TIC-XXX")
    _valve(page, 600, sample_y + 50, "FV-XXX")
    _text(page, 700, sample_y - 18, "LEGEND IS ALSO AVAILABLE AS legend.json — PREFIX / LINE-STYLE RULES ARE CONFIGURABLE.", 7.2, GRAY)


def create_demo_pdf(path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    width, height = 1190, 842
    for _ in range(3):
        doc.new_page(width=width, height=height)
    # Re-load each page before drawing.  PyMuPDF 2.x detaches Page objects
    # that were created by earlier new_page() calls, so keep the document as
    # the source of truth.
    _build_sheet1(doc.load_page(0), width, height)
    _build_sheet2(doc.load_page(1), width, height)
    _build_sheet3(doc.load_page(2), width, height)
    doc.set_metadata(
        {
            "title": "Synthetic P&ID Demo — Crude Oil Separation Train",
            "author": "pid2html offline generator",
            "subject": "Offline P&ID PDF to interactive HTML demo",
            "keywords": "P&ID, demo, offline",
        }
    )
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    return out


def ensure_demo_pdf(path: str | Path, rebuild: bool = False) -> Path:
    out = Path(path)
    if rebuild or not out.is_file() or out.stat().st_size < 1000:
        return create_demo_pdf(out)
    return out
