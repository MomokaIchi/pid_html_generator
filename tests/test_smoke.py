"""Offline smoke tests for the P&ID PDF -> HTML pipeline.

Run with:  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pid2html.analyze import analyze_pdf  # noqa: E402
from pid2html.build import build_html, default_edits, make_doc_id  # noqa: E402
from pid2html.demo import create_demo_pdf  # noqa: E402
from pid2html.legend import load_legend, parse_legend_page  # noqa: E402
from pid2html.pdf_extract import ExtractOptions, _extract_drawings, extract_pdf  # noqa: E402


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory(prefix="pid2html-test-")
        cls.pdf = Path(cls.tmp.name) / "demo_pid.pdf"
        create_demo_pdf(cls.pdf)
        cls.raw = extract_pdf(cls.pdf, ExtractOptions(mode="auto"))
        cls.legend = load_legend(None)
        cls.doc_id = make_doc_id(cls.pdf)
        cls.result = analyze_pdf(cls.raw, cls.legend, cls.doc_id)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_extraction_has_pages_and_text(self) -> None:
        self.assertEqual(self.raw["meta"]["pageCount"], 3)
        self.assertEqual(len(self.raw["pages"]), 3)
        self.assertTrue(any(page["text_lines"] for page in self.raw["pages"]))
        self.assertTrue(any(page["drawings"] for page in self.raw["pages"]))
        self.assertEqual(self.raw["pages"][0]["mode"], "vector")

    def test_equipment_and_line_tags(self) -> None:
        data = self.result["data"]
        page1 = data["pages"][0]
        tags = {tag["tag"]: tag for tag in page1["tags"]}
        self.assertIn("V-201", tags)
        self.assertIn("P-101A", tags)
        self.assertIn("FV-1001", tags)
        line_tags = [tag for tag in page1["tags"] if tag["kind"] == "pipe"]
        self.assertGreaterEqual(len(line_tags), 4)
        self.assertTrue(any('P-101' in tag["tag"] for tag in line_tags))
        self.assertEqual(tags["V-201"]["typeId"], "vessel")
        self.assertEqual(tags["FV-1001"]["typeId"], "flow-control-valve")

    def test_document_numbers_are_not_tags(self) -> None:
        all_text = [tag["tag"] for page in self.result["data"]["pages"] for tag in page["tags"]]
        self.assertNotIn("DEMO-001", all_text)
        self.assertFalse(any("DEMO-001" == value for value in all_text))

    def test_pipes_and_page_references(self) -> None:
        data = self.result["data"]
        self.assertGreater(sum(len(page["pipes"]) for page in data["pages"]), 20)
        self.assertGreaterEqual(len(data["pages"][0]["refs"]), 1)
        targets = {ref["target"] for ref in data["pages"][0]["refs"]}
        self.assertIn(2, targets)
        targets2 = {ref["target"] for ref in data["pages"][1]["refs"]}
        self.assertIn(1, targets2)

    def test_legend_page_detection(self) -> None:
        lines = self.raw["pages"][2]["text_lines"]
        detected = parse_legend_page(lines)
        prefixes = {item["prefix"] for item in detected}
        self.assertIn("P", prefixes)
        self.assertIn("ZR", prefixes)

    def test_html_is_self_contained(self) -> None:
        html = build_html(self.result["data"], self.result["renderPages"])
        self.assertIn('<script id="pid-data"', html)
        self.assertIn("page-template-1", html)
        self.assertIn("data:image/svg+xml", html)  # favicon in the shell
        # No external resource references; only inline style/script and data URIs.
        self.assertFalse(re.search(r'(?:src|href)="https?://', html))
        self.assertFalse(re.search(r"url\(\s*['\"]?https?://", html))
        self.assertIn("Content-Security-Policy", html)
        self.assertIn("connect-src 'none'", html)
        # The JSON payload must not break out of its script element.
        payload = re.search(r'<script id="pid-data" type="application/json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(payload)
        parsed = json.loads(payload.group(1))
        self.assertEqual(parsed["docId"], self.doc_id)

    def test_drawing_with_missing_linecap(self) -> None:
        """Some vector producers emit ``lineCap: None``; extraction must not fail."""

        class FakePage:
            def get_drawings(self):
                return [
                    {
                        "items": [("l", (0, 0), (10, 10))],
                        "rect": pymupdf.Rect(0, 0, 10, 10),
                        "color": (0, 0, 0),
                        "fill": None,
                        "width": 1.0,
                        "dashes": None,
                        "lineCap": None,
                        "lineJoin": None,
                        "closePath": False,
                    }
                ]

        drawings = _extract_drawings(FakePage(), pymupdf.Matrix(1, 0, 0, 1, 0, 0), (0, 0))
        self.assertEqual(len(drawings), 1)
        self.assertEqual(drawings[0]["cap"], 0)
        self.assertTrue(drawings[0]["d"].startswith("M0 0L10 10"))

    def test_default_edits_shape(self) -> None:
        edits = default_edits()
        self.assertEqual(edits["version"], 1)
        self.assertEqual(edits["tags"]["update"], {})
        self.assertEqual(edits["tags"]["delete"], [])
        self.assertEqual(edits["tags"]["add"], [])
        self.assertEqual(edits["notes"], [])


if __name__ == "__main__":
    unittest.main()
