#!/usr/bin/env python3

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from typing import Any
from unittest import mock

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, RectangleObject, TextStringObject,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "pdf_ingestion.py"
SPEC = importlib.util.spec_from_file_location("pdf_ingestion", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def markitdown_is_ready() -> bool:
    """Mirror the doctor: the pinned package in this runtime plus its command."""

    try:
        compatible = MODULE.markitdown_requirement_status().compatible
    except MODULE.IngestionError:
        return False
    return bool(compatible and MODULE.command_path("markitdown"))


def make_pdf(
    path: Path, *, blank_second_page: bool = False, active_content: bool = False,
) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
        NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
    })
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
    })
    commands = b"""
BT /F1 18 Tf 72 748 Td (1 Introduction) Tj ET
BT /F1 11 Tf 72 720 Td (This paper studies a synthetic economic question.) Tj ET
BT /F1 12 Tf 72 675 Td (y = a + b x   (1)) Tj ET
BT /F1 11 Tf 72 620 Td (Table 1: Summary statistics) Tj ET
72 590 m 372 590 l 372 500 l 72 500 l h S
72 560 m 372 560 l S 72 530 m 372 530 l S
172 590 m 172 500 l S 272 590 m 272 500 l S
BT /F1 10 Tf 82 570 Td (Variable) Tj 100 0 Td (Mean) Tj 100 0 Td (N) Tj ET
BT /F1 10 Tf 82 540 Td (Outcome) Tj 100 0 Td (2.0) Tj 100 0 Td (100) Tj ET
BT /F1 10 Tf 82 510 Td (Treatment) Tj 100 0 Td (0.5) Tj 100 0 Td (100) Tj ET
100 315 m 330 315 l 330 455 l 100 455 l h S
110 330 m 160 390 l 210 350 l 270 430 l 320 370 l S
BT /F1 11 Tf 100 290 Td (Figure 1: Synthetic trend) Tj ET
BT /F1 9 Tf 72 60 Td (Synthetic footer) Tj ET
"""
    stream = DecodedStreamObject()
    stream.set_data(commands)
    page[NameObject("/Contents")] = writer._add_object(stream)
    if blank_second_page:
        writer.add_blank_page(width=612, height=792)
    if active_content:
        # Document-level JavaScript in /Names /JavaScript, built directly:
        # PdfWriter.add_js is deprecated, and its add_open_action replacement
        # is not available at the pypdf floor in requirements-core.txt.
        javascript = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Action"),
            NameObject("/S"): NameObject("/JavaScript"),
            NameObject("/JS"): TextStringObject("app.alert('not executed')"),
        }))
        writer._root_object[NameObject("/Names")] = DictionaryObject({
            NameObject("/JavaScript"): DictionaryObject({
                NameObject("/Names"): ArrayObject([TextStringObject("ER-JS"), javascript]),
            }),
        })
        # Added after /Names exists, so /EmbeddedFiles joins the same dictionary.
        writer.add_attachment("note.txt", b"attachment is never opened")
        writer._root_object[NameObject("/OpenAction")] = DictionaryObject({
            NameObject("/S"): NameObject("/URI"),
            NameObject("/URI"): TextStringObject("https://example.invalid/document-open-action"),
        })
        for active_page in writer.pages:
            page_action = DictionaryObject({
                NameObject("/O"): DictionaryObject({
                    NameObject("/S"): NameObject("/URI"),
                    NameObject("/URI"): TextStringObject("https://example.invalid/page-action"),
                }),
            })
            active_page[NameObject("/AA")] = page_action
            annotation = DictionaryObject({
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Link"),
                NameObject("/Rect"): ArrayObject([NumberObject(0), NumberObject(0), NumberObject(10), NumberObject(10)]),
                NameObject("/A"): DictionaryObject({
                    NameObject("/S"): NameObject("/URI"),
                    NameObject("/URI"): TextStringObject("https://example.invalid/annotation-action"),
                }),
            })
            active_page[NameObject("/Annots")] = ArrayObject([writer._add_object(annotation)])
    with path.open("wb") as handle:
        writer.write(handle)


def make_layout_pdf(path: Path) -> None:
    """A portrait page with an overfull table row and a /Rotate 90 landscape table page."""
    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
        NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
    })
    font_ref = writer._add_object(font)
    pages = (
        b"""
BT /F1 11 Tf 72 720 Td (Table 2 reports the robustness checks for the main estimate.) Tj ET
BT /F1 10 Tf 72 690 Td (Outcome) Tj 90 0 Td (Baseline) Tj 90 0 Td (Controls) Tj 90 0 Td (Region trends) Tj 90 0 Td (Wild bootstrap) Tj 90 0 Td (Municipality clustered) Tj ET
BT /F1 10 Tf 72 670 Td (Log productivity) Tj 90 0 Td (0.034) Tj 90 0 Td (0.033) Tj 90 0 Td (0.030) Tj 90 0 Td (0.034) Tj 90 0 Td (0.035) Tj ET
""",
        # Content drawn in the rotated frame so that viewers show it upright.
        b"""
q 0 1 -1 0 612 0 cm
BT /F1 11 Tf 72 540 Td (Table 3: Landscape estimates by cohort) Tj ET
BT /F1 10 Tf 72 510 Td (Cohort   2011   2012   2013   2014   2015   2016   2017   2018) Tj ET
BT /F1 10 Tf 72 490 Td (Effect   0.021   0.027   0.030   0.033   0.035   0.036   0.034   0.031) Tj ET
Q
""",
    )
    for index, commands in enumerate(pages):
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
        })
        stream = DecodedStreamObject()
        stream.set_data(commands)
        page[NameObject("/Contents")] = writer._add_object(stream)
        if index == 1:
            page[NameObject("/Rotate")] = NumberObject(90)
    with path.open("wb") as handle:
        writer.write(handle)


def make_text_pdf(
    path: Path, pages: list[tuple[list[tuple[Any, ...]], str]], symbol: str = "",
    math_font: tuple[str, dict[int, str]] | None = None,
) -> None:
    """Pages of positioned text, each with extra drawing commands.

    An item is (x, y, text) or (x, y, text, size). A tilde in the text is drawn
    in a second font whose text layer gives ``symbol`` for it, as a math font
    with a broken character map does. ``math_font`` names that font and gives
    the glyph names of its codes; the tilde then draws its first code.
    """
    writer = PdfWriter()

    def font(code_map: str = "", named: tuple[str, dict[int, str]] | None = None) -> Any:
        value = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        })
        if named:
            value[NameObject("/BaseFont")] = NameObject(f"/{named[0]}")
            value[NameObject("/FontDescriptor")] = writer._add_object(DictionaryObject({
                NameObject("/Type"): NameObject("/FontDescriptor"),
                NameObject("/FontName"): NameObject(f"/{named[0]}"),
                NameObject("/Flags"): NumberObject(4),
                NameObject("/FontBBox"): ArrayObject([NumberObject(item) for item in (0, -200, 1000, 800)]),
                NameObject("/ItalicAngle"): NumberObject(0), NameObject("/StemV"): NumberObject(80),
                NameObject("/Ascent"): NumberObject(800), NameObject("/Descent"): NumberObject(-200),
                NameObject("/CapHeight"): NumberObject(700), NameObject("/MissingWidth"): NumberObject(500),
            }))
            value[NameObject("/Encoding")] = DictionaryObject({
                NameObject("/Type"): NameObject("/Encoding"),
                NameObject("/Differences"): ArrayObject([
                    item for code, name in named[1].items() for item in (NumberObject(code), NameObject(f"/{name}"))
                ]),
            })
        if code_map:
            mapping = DecodedStreamObject()
            mapping.set_data(
                b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapType 2 def\n"
                b"1 begincodespacerange <00> <FF> endcodespacerange\n"
                b"1 beginbfchar <7E> <" + code_map.encode("utf-16-be").hex().encode("ascii") + b"> endbfchar\n"
                b"endcmap end end"
            )
            value[NameObject("/ToUnicode")] = writer._add_object(mapping)
        return writer._add_object(value)

    fonts = DictionaryObject({NameObject("/F1"): font(), NameObject("/F2"): font(symbol, math_font)})
    drawn = "~" if math_font is None else f"\\{next(iter(math_font[1])):03o}"
    for items, drawing in pages:
        commands = [drawing]
        for x, y, text, *size in items:
            parts = [f"BT {x} {y} Td"]
            for index, piece in enumerate(re.split("(~)", text)):
                escaped = drawn if piece == "~" else (
                    piece.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                )
                parts.append(f"/F{1 + index % 2} {size[0] if size else 11} Tf ({escaped}) Tj")
            commands.append(" ".join([*parts, "ET"]))
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        stream = DecodedStreamObject()
        stream.set_data("\n".join(commands).encode("cp1252"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as handle:
        writer.write(handle)


def make_unicode_pdf(
    path: Path, pages: list[list[tuple[Any, ...]]], rules: list[tuple[float, ...]] = (),
    font: str = "DroidSansFallback",
) -> None:
    """Pages of (x, y, text) or (x, y, text, size) in a font that the skill bundles, with lines on the first page."""
    pdfmetrics.registerFont(TTFont(font, ROOT / "econ-review" / "assets" / "fonts" / f"{font}.ttf"))
    drawing = canvas.Canvas(str(path), pagesize=(612, 792))
    for index, items in enumerate(pages):
        for rule in rules if index == 0 else ():
            drawing.line(*rule)
        for x, y, text, *size in items:
            drawing.setFont(font, size[0] if size else 11)
            drawing.drawString(x, y, text)
        drawing.showPage()
    drawing.save()


def package(review: Path, source_id: str = "SRC-01") -> Path:
    return review / "evidence" / "pdf-ingestion" / source_id


def compatible_pdf_runtime() -> bool:
    try:
        MODULE.ensure_core_python_runtime()
    except MODULE.IngestionError:
        return False
    return all(shutil.which(command) for command in ("pdfinfo", "pdftotext", "pdftoppm"))


def pdf_cli_command(*arguments: str) -> list[str]:
    return [sys.executable, str(SCRIPT), *arguments]


class PdfCommandDiscoveryTests(unittest.TestCase):
    def test_pdf_cli_uses_current_python_environment(self) -> None:
        self.assertEqual(
            pdf_cli_command("doctor"),
            [sys.executable, str(SCRIPT), "doctor"],
        )

    def test_windows_python_console_script_is_found_beside_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "Scripts"
            scripts.mkdir()
            python = scripts / "python.exe"
            markitdown = scripts / "markitdown.exe"
            python.write_bytes(b"")
            markitdown.write_bytes(b"")
            markitdown.chmod(0o700)
            with mock.patch.object(MODULE.shutil, "which", return_value=None), \
                    mock.patch.object(MODULE.sys, "executable", str(python)):
                self.assertEqual(MODULE.command_path("markitdown", "Windows"), str(markitdown))

    def test_successful_renderer_stderr_is_deduplicated_into_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "renders"

            def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
                prefix = Path(command[-1])
                (prefix.parent / f"{prefix.name}-1.png").write_bytes(b"synthetic png")
                return subprocess.CompletedProcess(
                    command,
                    0,
                    b"",
                    b"Syntax Warning: malformed font\nSyntax Warning: malformed font\n\n",
                )

            warnings: list[str] = []
            with mock.patch.object(MODULE, "run", side_effect=fake_run):
                rendered = MODULE.render_pages(
                    Path("paper.pdf"), destination, 150, 1, warnings=warnings
                )
        self.assertEqual([path.name for path in rendered], ["page-0001.png"])
        self.assertEqual(
            warnings,
            ["pdftoppm renderer: Syntax Warning: malformed font"],
        )

    def test_text_subprocess_boundaries_decode_explicit_utf8(self) -> None:
        completed = subprocess.CompletedProcess(["pdfinfo"], 0, "Pages: 1\n", "")
        with mock.patch.object(MODULE.subprocess, "run", return_value=completed) as runner:
            MODULE.run(["pdfinfo", "paper.pdf"], text=True)
        self.assertEqual(runner.call_args.kwargs["encoding"], "utf-8")
        self.assertEqual(runner.call_args.kwargs["errors"], "replace")

        version = subprocess.CompletedProcess(["pdfinfo", "-v"], 0, "pdfinfo 1.0\n", "")
        with mock.patch.object(MODULE, "command_path", return_value="/bin/pdfinfo"), \
                mock.patch.object(MODULE.subprocess, "run", return_value=version) as runner:
            self.assertEqual(MODULE.command_version("pdfinfo", ["-v"]), "pdfinfo 1.0")
        self.assertEqual(runner.call_args.kwargs["encoding"], "utf-8")
        self.assertEqual(runner.call_args.kwargs["errors"], "replace")

    @unittest.skipIf(os.name == "nt", "the stand-in tool is a shell script")
    def test_ingestion_finds_tools_beside_the_interpreter_as_the_doctor_does(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            python = Path(tmp) / "python3"
            pdfinfo = Path(tmp) / "pdfinfo"
            pdfinfo.write_text("#!/bin/sh\necho 'Pages: 3'\n", encoding="utf-8")
            pdfinfo.chmod(0o700)
            with mock.patch.dict(MODULE.os.environ, {"PATH": "/nonexistent"}), \
                    mock.patch.object(MODULE.sys, "executable", str(python)):
                self.assertEqual(MODULE.command_path("pdfinfo"), str(pdfinfo))
                self.assertEqual(MODULE.parse_pdfinfo(Path("paper.pdf")), {"Pages": "3"})
                with self.assertRaisesRegex(MODULE.IngestionError, "unavailable: pdftotext"):
                    MODULE.run(["pdftotext", "-v"])


class PdfXmlSanitizationTests(unittest.TestCase):
    def test_xml_forbidden_control_is_removed_only_from_parser_input_and_recorded(self) -> None:
        fixture = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml"><body><doc>'
            '<page width="612" height="792"><flow><block xMin="72" yMin="72" xMax="300" yMax="100">'
            '<line><word>alpha\x0fbeta</word></line>'
            '</block></flow></page></doc></body></html>'
        ).encode("utf-8")

        def fake_pdftotext(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
            # parse_bbox_layout also asks pdfinfo for page rotations; only the
            # pdftotext call writes its output file (never the input PDF path).
            if Path(str(command[0])).name == "pdftotext":
                Path(command[-1]).write_bytes(fixture)
            return subprocess.CompletedProcess(command, 0, b"", b"")

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(MODULE, "run", side_effect=fake_pdftotext):
            pages, blocks, repairs = MODULE.parse_bbox_layout(
                Path("unused.pdf"), Path(tmp), "SRC-01",
            )
        self.assertEqual(len(pages), 1)
        self.assertEqual(blocks[0]["raw_text"], "alphabeta")
        self.assertEqual(repairs["xml_forbidden_control_count"], 1)
        self.assertEqual(repairs["xml_forbidden_codepoints"], ["U+000F"])
        self.assertNotEqual(repairs["raw_xhtml_sha256"], repairs["parser_input_sha256"])
        self.assertEqual(repairs["action"], "removed_xml_forbidden_controls_from_parser_input")

    def test_portable_paths_and_logical_block_order_fail_closed(self) -> None:
        self.assertEqual(MODULE.safe_relative("evidence/pdf-ingestion/SRC-01"), "evidence/pdf-ingestion/SRC-01")
        self.assertEqual(
            MODULE.safe_relative(PureWindowsPath("evidence/pdf-ingestion/SRC-01")),
            "evidence/pdf-ingestion/SRC-01",
        )
        for unsafe in (
            "/absolute/path", "../escape", "evidence\\windows", "C:/drive/path",
            "evidence//double", "evidence/./dot", "evidence/\x00control",
            "evidence/decomposed-e\u0301", "evidence/trailing.", "evidence/AUX/file.json",
            "evidence/ padded/file.json",
        ):
            with self.assertRaisesRegex(MODULE.IngestionError, "safe and relative"):
                MODULE.safe_relative(unsafe)

        blocks = [
            {"id": "left-1", "page": 1, "bbox": [10, 10, 100, 20]},
            {"id": "left-2", "page": 1, "bbox": [10, 30, 100, 40]},
            {"id": "right-1", "page": 1, "bbox": [200, 10, 300, 20]},
        ]
        self.assertEqual(
            [row["id"] for row in MODULE.page_blocks(blocks)[1]],
            ["left-1", "left-2", "right-1"],
            "two-column content-stream order must not be interleaved by a global y/x sort",
        )

    def test_ocr_language_is_passed_as_one_non_shell_argument(self) -> None:
        completed = subprocess.CompletedProcess([], 0, b"recognized", b"")
        with mock.patch.object(MODULE, "run", return_value=completed) as runner:
            self.assertEqual(MODULE.extract_ocr(Path("page.png"), "eng+fra"), "recognized")
        self.assertEqual(runner.call_args.args[0][4], "eng+fra")

    def test_image_verification_rejects_disguised_or_truncated_assets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.png"
            path.write_text("<html>not an image</html>", encoding="utf-8")
            with self.assertRaisesRegex(MODULE.IngestionError, "not a decodable image"):
                MODULE.verified_image_shape(path, "page render")


class PdfCandidateClassificationTests(unittest.TestCase):
    @staticmethod
    def classify(text: str, *, y0: float = 100.0, y1: float = 140.0) -> tuple[str, str]:
        return MODULE.classify_block({
            "raw_text": text,
            "bbox": [72.0, y0, 540.0, y1],
            "page_height": 792.0,
        }, set())

    def test_caption_prefixes_and_identifier_styles_are_design_agnostic(self) -> None:
        cases = {
            "Table 1: Summary statistics": "caption_table",
            "Table 1 Summary statistics": "caption_table",
            "Appendix Table A.1: Matching rate analysis": "caption_table",
            "Online Appendix Figure OA.2 - Robustness results": "caption_figure",
            "Online Supplementary Appendix Table S1 Results": "caption_table",
            "Supplemental Appendix Fig. B-3. Dynamics": "caption_figure",
            "Supporting Information Figure 2b: Sample construction": "caption_figure",
            "Figure IV: Equilibrium regions": "caption_figure",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.classify(text)[0], expected)

    def test_repeated_top_caption_is_not_discarded_as_a_running_header(self) -> None:
        text = "Table 1: Results (continued)"
        block = {
            "raw_text": text,
            "bbox": [72.0, 20.0, 540.0, 50.0],
            "page_height": 792.0,
        }
        normalized = "table #: results (continued)"
        self.assertEqual(
            MODULE.classify_block(block, {("top", normalized)})[0],
            "caption_table",
        )

    def test_a_running_head_below_the_usual_margin_is_found(self) -> None:
        def block(page: int, y0: float, text: str) -> dict[str, Any]:
            return {"page": page, "raw_text": text, "bbox": [72.0, y0, 300.0, y0 + 10], "page_height": 842.0}

        blocks = [row for page in range(2, 8) for row in (
            block(page, 104.0, f"{page} Journal of Examples"), block(page, 140.0, f"The text of page {page} starts here."),
        )]
        cells = [block(7, 760.0, f"0.{number}") for number in range(20, 26)]
        repeated = MODULE.repeated_margin_blocks([*blocks, *cells], 7)
        kinds = [MODULE.classify_block(row, repeated)[0] for row in blocks]
        self.assertEqual(kinds, ["header_footer", "paragraph"] * 6)
        # The numbers in the last row of one table are not a running foot.
        self.assertNotIn("header_footer", [MODULE.classify_block(row, repeated)[0] for row in cells])

    def test_narrative_cross_references_are_not_captions(self) -> None:
        prose = (
            "Table A.2 summarizes the ownership-spell dataset constructed from the matched records.",
            "Figure B.1 plots the geographical distribution of the cities.",
            "Appendix Table D.1 reports the corresponding estimates.",
            "Table 2 and Figure 3 provide the remaining results.",
            "Table 4 is discussed in the next section.",
            "Table 5 collects robustness checks. Column (1) repeats the main specification.",
            "Figure 2 in Appendix B plots the raw data.",
            "Figure 4 panel (a) compares the two groups.",
            "Table 5. We then turn to the mechanism behind the",
            "Table 5. Column (1) repeats the main specification.",
        )
        for text in prose:
            with self.subTest(text=text):
                self.assertEqual(self.classify(text)[0], "paragraph")
        for text in ("Table 5 Robustness", "Table 5. Robustness", "Table 5 continued", "Table 5 (continued)"):
            with self.subTest(text=text):
                self.assertEqual(self.classify(text)[0], "caption_table")

    def test_clear_prose_equalities_are_not_equation_candidates(self) -> None:
        prose = (
            "26 The results are robust to alternative lag lengths of p = 2 and p = 6.",
            "The calibration sets p = 2 and q = 6.",
        )
        for text in prose:
            with self.subTest(text=text):
                self.assertNotEqual(self.classify(text, y0=670.0, y1=690.0)[0], "equation_candidate")
        for equation in ("p = 2\nq = 6", "y = a + b x   (1)"):
            with self.subTest(equation=equation):
                self.assertEqual(self.classify(equation)[0], "equation_candidate")

    def test_math_fragments_are_not_promoted_to_outline_headings(self) -> None:
        for fragment in (
            "E t Λ t,t+1",
            "y w,t",
            "i t+s−1",
        ):
            with self.subTest(fragment=fragment):
                self.assertNotEqual(self.classify(fragment)[0], "heading")
        self.assertEqual(self.classify("A Introduction")[0], "heading")
        self.assertEqual(self.classify("INTRODUCTION")[0], "heading")
        # A line of a sentence that happens to start with a single letter.
        self.assertNotEqual(self.classify("a municipality, commercial providers connected local firms")[0], "heading")
        self.assertFalse(MODULE.math_dominated_heading_text("Section α"))
        self.assertFalse(MODULE.math_dominated_heading_text("Risk-sharing"))
        self.assertFalse(MODULE.math_dominated_heading_text("β convergence"))
        self.assertFalse(MODULE.math_dominated_heading_text("IV estimation"))
        self.assertFalse(MODULE.math_dominated_heading_text("α model 2"))
        self.assertFalse(MODULE.math_dominated_heading_text("(a) Baseline results"))
        self.assertFalse(MODULE.math_dominated_heading_text("(b) Robustness checks"))
        self.assertFalse(MODULE.math_dominated_heading_text("(i) Introduction"))

    def test_categorical_figure_legend_is_not_an_equation_candidate(self) -> None:
        legend = (
            "Perfect Banking Competition (N =\n"
            "Oligopoly (N = 3)\n"
            "Monopoly (N = 1)"
        )
        self.assertEqual(self.classify(legend)[0], "paragraph")
        self.assertEqual(self.classify("N = 3\nM = 1")[0], "equation_candidate")

    def test_east_asian_captions(self) -> None:
        tables = (
            "表1 描述性统计", "表 2：基准回归", "表１　変数の定義", "第1表 記述統計", "表A1 稳健性检验", "附表1 变量定义", "续表2",
            "表5 是否上市", "表 6 汇报质量与融资约束", "表7 机制检验。", "<표 1> 기초통계량", "표 3. 회귀분석 결과", "表二 描述統計",
            "表Ⅱ 基准回归", "表IV 主要结果", "续表", "（續表）", "表‐2 記述統計", "<Table 1> List of Firms", "〈Table 3.1〉 기초통계량",
            "<Table A-1> Estimates by Region", "<Table 7>",
        )
        figures = (
            "图1 平行趋势检验", "圖 2：動態效果", "図3 推定結果", "第2図 雇用の推移", "[그림 1] 동태적 효과", "图5 为什么数字金融重要",
            "图 6 展示效应", "图 3.1: 并排放置图片的示意。", "図−1 推計結果", "図1 はじめての雇用", "[Figure 2] Trends of Wages",
        )
        for kind, texts in (("caption_table", tables), ("caption_figure", figures)):
            for text in texts:
                with self.subTest(text=text):
                    self.assertEqual(self.classify(text)[0], kind)

    def test_a_caption_in_two_languages_is_one_caption(self) -> None:
        def found(*captions: tuple[str, float, float]) -> list[str]:
            rows = [{"raw_text": text, "bbox": [x, y, x + 150, y + 9]} for text, x, y in captions]
            for row in rows:
                row["kind"] = self.classify(row["raw_text"])[0]
                self.assertTrue(row["kind"].startswith("caption"))
            return [row["raw_text"] for row, _ in MODULE.translated_captions(rows)]

        japanese, english = "表１ 賃金の記述統計", "Table 1 Descriptive statistics of wages"
        self.assertEqual(found((japanese, 80, 90), (english, 70, 102)), [english])
        self.assertEqual(found((english, 70, 90), (japanese, 80, 102)), [japanese])
        self.assertEqual(found(("図2 賃金の推移", 80, 300), ("Fig. 2 Wages over time", 80, 311)), ["Fig. 2 Wages over time"])
        for text, x, y in (
            ("Table 2 Descriptive statistics of wages", 70, 102), ("Figure 1 Wages over time", 70, 102),
            (english, 320, 102), (english, 70, 300), ("表1 賃金の記述統計（続き）", 80, 102),
        ):
            with self.subTest(text=text, x=x, y=y):
                self.assertEqual(found((japanese, 80, 90), (text, x, y)), [])
        for above, below, same in (
            ("図1a 賃金の推移", "Figure 1b Employment", False), ("図A1 賃金の推移", "Figure B1 Employment", False),
            ("図1a 賃金の推移", "Figure 1a Wages", True), ("附表1 变量定义", "Table A1 Definitions", True), ("図3-2 賃金の推移", "Figure 3-2 Wages", True),
        ):
            with self.subTest(above=above, below=below):
                self.assertEqual(found((above, 80, 90), (below, 80, 102)), [below] if same else [])

    def test_east_asian_sentences_about_an_exhibit_are_not_captions(self) -> None:
        for text in (
            "表1报告了主要变量的描述性统计。", "表 2 汇报了基准回归，被解释变量为投资。", "表3中第（1）列加入了控制变量", "图1和图2显示",
            "表4的结果表明", "表1は記述統計を示している。", "第2図は雇用の推移である", "표 1은 기초통계량을 보여준다.", "그림 2에서 보듯이",
            "代表3个地区的企业", "表面2层结构", "그림 4-(b)는 고용률의 추이이다", "<표 3> (4)열에서는 임금을 통제하였다", "(표 2 참조). 임금은 올랐다",
            "<Figure 2> 패널 B는 자영업자를 나타낸다", "<Table 1>은 기초통계량을 보여 준다", "<Table 2> shows the estimates",
            "(Table 2) and the text", "[Table 2]",
            "表 2 A 部分报告了稳健性检验", "表2中前三列为企业的投资", "圖 3 為 2001 年至 2010 年的匯率",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.classify(text)[0], "paragraph")

    def test_a_page_number_between_dashes_is_not_a_footnote(self) -> None:
        for text in ("— １３ —", "- 7 -", "·125·"):
            self.assertEqual(self.classify(text, y0=690, y1=700)[0], "header_footer")
        for text in ("— １３", "13", "-0.12-"):
            self.assertEqual(self.classify(text, y0=690, y1=700)[0], "footnote")

    def test_east_asian_headings(self) -> None:
        for text in (
            "一、引言", "（二）数据来源", "第三章 研究设计", "3 实证结果", "3.2 变量定义", "3．稳健性检验", "2 データと推定方法", "Ⅳ. 분석결과",
            "제2절 선행연구", "壹、緒論", "參︑實證結果", "摘要", "摘　要", "参考文献", "はじめに", "おわりに", "결론", "结论与政策建议",
            "一 引言", "附录 A 数据说明", "附录一：证明", "付録1 データの出所", "要約", "4 倍差法估计", "3 个案分析", "3 家族企业",
            "3 분석결과", "2 시계열 자료", "3.1. 개별 효과",
            "３－２．賃金の推計", "４−１−２．頑健性の確認", "２．家計の貯蓄率", "3 家計の貯蓄率", "3 日本の労働市場", "12 月次データの出所",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.classify(text)[0], "heading")
        for text in (
            "10 年间企业数量增长了一倍", "二、三线城市的房价", "3 个地区的企业", "结论与政策建议。", "本文的结论", "10 년간의 자료를 이용하여.",
            "2.4 断行和断页............ 15", "2015 年", "数字金融 0.052", "3 倍以上的企业", "附录A中给出了证明",
            "3 년 이내에 폐업한 기업의 비중", "5 등급의 비중이 높다", "20 조 원을 지출한 정부", "35.217***(고정효과)", "4.250(확률효과)",
            "30 日後に受け取る金額を尋ねた", "4 月以降の賃金を比べると", "65 歳以上の世帯を除いた", "10-12 月期の賃金", "3.25 倍に増えた企業",
        ):
            with self.subTest(text=text):
                self.assertNotEqual(self.classify(text)[0], "heading")

    def test_east_asian_sentences_with_incidental_mathematics_are_not_equations(self) -> None:
        for text in (
            "本文假定折现因子 β = 0.96，劳动供给弹性 σ = 0.5。", "若 β > 0，则表明数字金融缓解了融资约束\n并且 γ < 0。",
            "其中 β = 0.96，σ = 0.5。", "割引因子は β = 0.96 とし、弾力性は σ = 0.5 と置く。", "할인인자는 β = 0.96으로 설정하였다.",
        ):
            with self.subTest(text=text):
                self.assertNotEqual(self.classify(text)[0], "equation_candidate")
                self.assertFalse(MODULE.equation_part(text))
        for text in ("创新 = α + β 数字金融 + ε （1）", "Y = α + βX + ε （3）", "计量模型设定如下：\nY = α + βX + ε (3)"):
            with self.subTest(text=text):
                self.assertEqual(self.classify(text)[0], "equation_candidate")

    def test_an_east_asian_character_counts_with_its_width_and_its_meaning(self) -> None:
        text = "数字金融显著缓解了中小企业的融资约束" * 20
        self.assertEqual(self.classify(text[:300], y0=700, y1=740)[0], "footnote")
        self.assertEqual(self.classify(text, y0=700, y1=740)[0], "paragraph")
        self.assertTrue(MODULE.prose_block({"raw_text": text[:50], "bbox": [72, 100, 540, 130]}, 612))
        self.assertFalse(MODULE.prose_block({"raw_text": text[:20], "bbox": [72, 100, 540, 130]}, 612))
        self.assertFalse(MODULE.prose_block({"raw_text": text[:33], "bbox": [200, 100, 530, 112]}, 612), "a long cell")
        blocks = [{"id": "B1", "kind": "paragraph", "raw_text": "データの々とβ", "page": 1, "bbox": [72, 100, 540, 130]}]
        self.assertEqual([row["symbol"] for row in MODULE.symbol_inventory(blocks)], ["β"])
        # The number stands at the right edge of the left column of two.
        rows = [{"raw_text": text, "bbox": bbox, "kind": "paragraph"} for text, bbox in (
            ("本文的计量模型如下，其中下标分别表示企业与年份", [72, 100, 300, 112]), ("Y = α + βX + ε", [130, 120, 200, 132]),
            ("（1）", [275, 120, 297, 132]), ("控制变量", [320, 100, 540, 112]),
        )]
        joined, _ = MODULE.numbered_equations(rows)
        self.assertEqual([group["number"]["raw_text"] for group in joined], ["（1）"])

    def test_lines_of_chinese_text_are_not_taken_for_the_table(self) -> None:
        def block(name: str, x0: float, y0: float, x1: float, text: str, kind: str = "paragraph") -> dict[str, Any]:
            return {
                "id": name, "kind": kind, "raw_text": text, "bbox": [x0, y0, x1, y0 + 11], "page_width": 595,
                "page_height": 842,
            }

        line = "本文利用上市企业的面板数据考察数字金融对融资约束的影响并在此基础上检验其作用机制"
        above = [block(f"A{index}", 71, 80 + 27 * index, 524, line) for index in range(18)]
        caption = block("C", 260, 580, 340, "表1 描述性统计", "caption_table")
        cells = [block(f"T{x}{y}", x, y, x + 30, "0.33") for y in (610, 630, 650) for x in (230, 290, 340)]
        below = [block(f"B{y}", 71, y, 524, line) for y in (690, 717)]
        _, top, _, bottom = MODULE.region_from_caption(caption, "table", [*above, caption, *cells, *below])
        self.assertGreater(top, 570)
        self.assertTrue(660 < bottom < 690, bottom)

    def test_east_asian_notes_belong_to_their_exhibit(self) -> None:
        for text in (
            "注：括号内为标准误。", "资料来源：作者整理。", "（注）標準誤差は括弧内。", "出所：労働力調査", "（資料）厚生労働省", "주: 괄호 안은 표준오차", "자료: 통계청",
        ):
            self.assertTrue(MODULE.object_note({"raw_text": text}), text)
        for text in ("注意到这一结果", "数据来源于国家统计局", "주요 변수"):
            self.assertFalse(MODULE.object_note({"raw_text": text}), text)

    def test_detector_contract_changes_current_but_not_legacy_fingerprints(self) -> None:
        configuration = {"source_id": "SRC-01", "source_role": "manuscript"}
        toolchain = {"primary": {"name": "pdftotext", "version": "synthetic"}}
        current = MODULE.pipeline_fingerprint(
            configuration, toolchain,
            detector_contract={"version": "1", "source_sha256": "a" * 64},
        )
        changed = MODULE.pipeline_fingerprint(
            configuration, toolchain,
            detector_contract={"version": "1", "source_sha256": "b" * 64},
        )
        self.assertNotEqual(current, changed)
        legacy_a = MODULE.pipeline_fingerprint(
            configuration, toolchain, pipeline_version="0.2",
            detector_contract={"version": "1", "source_sha256": "a" * 64},
        )
        legacy_b = MODULE.pipeline_fingerprint(
            configuration, toolchain, pipeline_version="0.2",
            detector_contract={"version": "1", "source_sha256": "b" * 64},
        )
        self.assertEqual(legacy_a, legacy_b)


class EastAsianLineTests(unittest.TestCase):
    @staticmethod
    def words(*items: tuple[float, float, str]) -> list[dict[str, Any]]:
        return [{"text": text, "bbox": [x0, 100.0, x1, 112.0]} for x0, x1, text in items]

    def test_pieces_of_a_stretched_line_are_joined(self) -> None:
        self.assertEqual(
            MODULE.joined_pieces(self.words((72, 120, "数字金融"), (123, 170, "缓解了"), (174, 190, "DID"), (194, 240, "约束"))),
            ["数字金融缓解了", "DID", "约束"],
        )
        # The cells of a table, two names, and Korean words stay apart.
        self.assertEqual(
            MODULE.joined_pieces(self.words((72, 110, "变量"), (140, 180, "均值"), (184, 220, "한국"), (223, 250, "경제"))),
            ["变量", "均值", "한국", "경제"],
        )
        # Two numbers in narrow columns stay two numbers; the digits of one number stay together.
        self.assertEqual(
            MODULE.joined_pieces(self.words((130, 170, "２０１７"), (175, 215, "２０１８"), (217, 227, "年"))), ["２０１７", "２０１８年"],
        )

    @staticmethod
    def read(*blocks: list[list[tuple[float, float, float, float, str]]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """The blocks and the page record for what Poppler returns: blocks of lines of (left, top, right, bottom, text)."""
        def box(words: list[tuple[Any, ...]]) -> str:
            x0, y0, x1, y1 = (pick(word[index] for word in words) for index, pick in enumerate((min, min, max, max)))
            return f'xMin="{x0}" yMin="{y0}" xMax="{x1}" yMax="{y1}"'

        page = "".join(
            f"<block {box([word for line in lines for word in line])}>" + "".join(
                f"<line {box(line)}>" + "".join(f"<word {box([word])}>{word[4]}</word>" for word in line) + "</line>"
                for line in lines
            ) + "</block>" for lines in blocks
        )
        xhtml = f'<html xmlns="http://www.w3.org/1999/xhtml"><body><page width="595" height="842">{page}</page></body></html>'

        def pdftotext(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
            if Path(str(command[0])).name == "pdftotext":
                Path(command[-1]).write_text(xhtml, encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, b"", b"")

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(MODULE, "run", side_effect=pdftotext):
            (page_record,), rows, _ = MODULE.parse_bbox_layout(Path("unused.pdf"), Path(tmp), "SRC-01")
        return rows, page_record

    def test_the_private_signs_of_chinese_journals_are_read(self) -> None:
        rows, page = self.read([[
            (72, 100, 160, 112, "系数为０\U001001b0"), (162, 100, 190, 112, "０６６９ꎬ"), (192, 100, 300, 112, "见«规划»ꎮ"),
            (302, 100, 360, 112, "ＰＳＭ￣ＤＩＤ"),
        ]])
        self.assertEqual(rows[0]["raw_text"], "系数为０．０６６９，见《规划》。ＰＳＭ-ＤＩＤ")
        self.assertEqual(page["unreadable_glyphs"], [])
        # French quotation marks, and these signs in other text, stay.
        for text in ("«effet» a￣b 数", "Ｙ＝￣Ｘ＋β"):
            self.assertEqual(self.read([[(72, 100, 300, 112, text)]])[0][0]["raw_text"], text)
        self.assertEqual(MODULE.likely_glyph("\ue012", "ABCDEF+O3-PK748602"), "*")

    def test_a_line_divided_between_its_digits_is_put_together(self) -> None:
        rows, _ = self.read([
            [(126, 100, 300, 110, "２１年的样本企业")], [(72, 100, 131, 110, "本文选取２０")], [(72, 118, 300, 128, "并剔除金融企业")],
        ])
        self.assertEqual(rows[0]["raw_text"], "本文选取２０２１年的样本企业\n并剔除金融企业")
        # Two cells of a table, and lines that touch without full-width text, stay as they are.
        rows, _ = self.read([[(140, 100, 180, 110, "均值")], [(72, 100, 120, 110, "变量")]])
        self.assertEqual(rows[0]["raw_text"], "均值\n变量")
        rows, _ = self.read([[(115, 100, 160, 110, "2021")], [(72, 100, 120, 110, "in 20")]])
        self.assertEqual(rows[0]["raw_text"], "2021\nin 20")

    def test_a_watermark_is_not_part_of_the_text(self) -> None:
        rows, page = self.read([[(72, 100, 500, 112, "本文考察数字金融如何缓解")]], [[(540, 90, 620, 164, "经")]])
        self.assertEqual([MODULE.classify_block(row, set())[0] for row in rows], ["paragraph", "header_footer"])
        self.assertEqual(page["layout_warnings"], [])

    def test_english_words_in_full_width_letters_keep_their_spaces(self) -> None:
        rows, _ = self.read([[
            (72, 100, 130, 112, "Ｂａｎｋ"), (131.8, 100, 190, 112, "Ｃｒｅｄｉｔ，"), (191.8, 100, 250, 112, "Ｎｏ．"),
            (251.8, 100, 260, 112, "３"), (260.1, 100, 300, 112, "ｉｔ"),
        ]])
        self.assertEqual(rows[0]["raw_text"], "Ｂａｎｋ Ｃｒｅｄｉｔ， Ｎｏ．３ｉｔ")

    def joined(self, *items: tuple[float, float, float, str]) -> list[str]:
        """The text of each block after its label was put back; an item is (left, right, top, text)."""
        blocks = [
            {"bbox": [x0, y0, x1, y0 + 12], "lines": [[{"text": text, "bbox": [x0, y0, x1, y0 + 12]}]]}
            for x0, x1, y0, text in items
        ]
        return ["|".join(" ".join(word["text"] for word in line) for line in block["lines"])
                for block in MODULE.join_labels(blocks, set())]

    def test_a_detached_number_goes_back_to_its_title(self) -> None:
        self.assertEqual(self.joined((72, 80, 100, "2"), (98, 200, 100, "データと推定方法")), ["2 データと推定方法"])
        self.assertEqual(self.joined((72, 90, 100, "II."), (105, 200, 100, "선행연구")), ["II. 선행연구"])
        self.assertEqual(self.joined((64, 96, 100, "（一）"), (106, 148, 100, "计量模型")), ["（一） 计量模型"])
        self.assertEqual(self.joined((64, 88, 100, "貳、"), (106, 148, 100, "研究方法")), ["貳、 研究方法"])
        # A label alone in its line stays.
        for label in ("表一", "図二", "제1장", "그림 2", "<표 1>", "<Table 1>"):
            self.assertEqual(self.joined((200, 240, 100, label), (72, 400, 120, "地区与年份")), [label, "地区与年份"])
        self.assertEqual(
            self.joined((200, 225, 100, "表 1"), (72, 80, 300, "0.5"), (240, 330, 100, "描述性统计")),
            ["表 1 描述性统计", "0.5"],
        )
        self.assertEqual(self.joined((200, 235, 100, "圖 4(b)"), (245, 330, 100, "動態效果")), ["圖 4(b) 動態效果"])
        # The number at the left margin, and the title in the middle of the page.
        self.assertEqual(
            self.joined((72, 90, 100, "表２"), (250, 350, 100, "变量定义"), (72, 528, 200, "正文")), ["表２ 变量定义", "正文"],
        )
        # The box of a full-width digit can be twice as high as that of the title.
        rows, _ = self.read(
            [[(95, 205, 100, 215, "表"), (100, 202, 110, 224, "１")]], [[(270, 205, 342, 215, "样本分布")]], [[(76, 240, 536, 250, "正文")]],
        )
        self.assertEqual([row["raw_text"] for row in rows], ["表１ 样本分布", "正文"])

    def test_the_title_of_a_caption_may_be_centered_far_from_its_label(self) -> None:
        text = (72, 432, 60, "본문은 여기에서 시작한다")
        for x0, x1 in ((225, 325), (202, 302)):  # In the rest of the line, or in the whole line.
            self.assertEqual(self.joined(text, (72, 118, 100, "<Table 1>"), (x0, x1, 100, "Summary Statistics"))[1:],
                             ["<Table 1> Summary Statistics"])
        for row in (
            # The text of the other column, and the cells of a table.
            [text, (100, 146, 100, "<표 1>"), (260, 432, 100, "본 연구는 다음과 같이 구성된다")],
            [text, (72, 118, 100, "<표 1>"), (225, 260, 100, "평균"), (300, 325, 100, "편차")],
        ):
            self.assertEqual(self.joined(*row), [item[3] for item in row])

    def test_a_spaced_section_title_is_one_block(self) -> None:
        self.assertEqual(self.joined((230, 270, 100, "壹、前"), (285, 299, 100, "言")), ["壹、前 言"])
        self.assertEqual(self.joined((247, 261, 100, "摘"), (289, 303, 100, "要"), (72, 500, 130, "正文")), ["摘 要", "正文"])
        for name in ("壹、前 言", "摘 要"):
            self.assertTrue(MODULE.east_asian_heading(name), name)
        for row in ([(72, 84, 100, "男"), (98, 110, 100, "女")], [(72, 110, 100, "本文的结"), (120, 132, 100, "论")]):
            self.assertEqual(self.joined(*row), [text for *_, text in row])

    def test_an_equation_in_the_other_column_does_not_divide_a_title(self) -> None:
        row = [(76, 84, 100, "5"), (100, 228, 100, "Ss モデルとその含意"), (370, 458, 100, "x = p + b - q + c - d"), (522, 534, 100, "(6)")]
        self.assertEqual(self.joined(*row)[0], "5 Ss モデルとその含意")

    def test_other_text_beside_a_number_stays_where_it_is(self) -> None:
        for row in (
            [(72, 80, 100, "2"), (98, 200, 100, "Data")],
            [(72, 80, 100, "2"), (98, 140, 100, "东部地区"), (200, 230, 100, "0.52")],
            [(72, 80, 100, "2"), (200, 300, 100, "推定方法")],
            [(72, 80, 100, "2"), (250, 350, 100, "推定方法"), (72, 528, 200, "本文")],
            [(72, 90, 100, "表2"), (316, 528, 100, "本文的样本包括上市企业"), (72, 528, 200, "正文")],
        ):
            self.assertEqual(self.joined(*row), [text for *_, text in row])
        # A list whose numbers stand apart: no title is written twice.
        def line(x0: float, x1: float, y: float, text: str) -> list[dict[str, Any]]:
            return [{"text": text, "bbox": [x0, y, x1, y + 12]}]

        numbers = [{"bbox": [72, y, 80, y + 12], "lines": [line(72, 80, y, n)]} for y, n in ((100, "1"), (114, "2"))]
        titles = {"bbox": [98, 100, 180, 126], "lines": [line(98, 180, 100, "样本选择"), line(98, 180, 114, "变量定义")]}
        self.assertEqual([len(block["lines"]) for block in MODULE.join_labels([*numbers, titles], set())], [2, 1])


class ColumnOrderTests(unittest.TestCase):
    """Pages with an item (x, y, text, size) for each printed line; the text of a line says where it belongs."""

    @staticmethod
    def column(x: float, name: str, top: float, count: int, leading: float = 22) -> list[tuple[Any, ...]]:
        return [
            (x, top - leading * index, f"{name}{index:02d} zones with a higher wage floor lose some jobs", 9.5)
            for index in range(count)
        ]

    def two_columns(self, top: float = 740, count: int = 30, leading: float = 22) -> list[tuple[Any, ...]]:
        return self.column(60, "left", top, count, leading) + self.column(316, "right", top, count, leading)

    @staticmethod
    def read(pages: list[list[tuple[Any, ...]]]) -> tuple[list[list[str]], list[dict[str, Any]]]:
        """The first word of every line, page by page, and the page records."""
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "columns.pdf"
            make_text_pdf(pdf, [(items, "") for items in pages])
            records, blocks, _ = MODULE.parse_bbox_layout(pdf, Path(tmp), "SRC-01")
        return [
            [line.split()[0] for block in blocks if block["page"] == page for line in block["raw_text"].splitlines()]
            for page in range(1, len(pages) + 1)
        ], records

    def as_poppler_reads(self, pages: list[list[tuple[Any, ...]]]) -> list[list[str]]:
        with mock.patch.object(MODULE, "two_column_order", side_effect=lambda layout, _: (layout, [False] * len(layout))):
            return self.read(pages)[0]

    LEFT = [f"left{index:02d}" for index in range(30)]
    RIGHT = [f"right{index:02d}" for index in range(30)]

    def test_widely_spaced_columns_are_read_one_after_the_other(self) -> None:
        first = [
            (120, 750, "The minimum wage and the size of firms in commuting zones", 14), (150, 720, "Anna Author"),
            (380, 720, "Berta Writer"), *self.two_columns(top=660, count=28),
        ]
        pages = [first, self.two_columns()]
        self.assertNotEqual(self.as_poppler_reads(pages)[1], self.LEFT + self.RIGHT, "Poppler reads this page correctly")
        order, records = self.read(pages)
        self.assertEqual(order, [["The", "Anna", "Berta", *self.LEFT[:28], *self.RIGHT[:28]], self.LEFT + self.RIGHT])
        self.assertEqual([page["layout_warnings"] for page in records], [[], []])

    def test_a_heading_at_the_top_of_each_column_stays_with_its_column(self) -> None:
        title = (120, 750, "The minimum wage and the size of firms in commuting zones", 14)
        first = [title, (60, 682, "Introduction", 12), (316, 682, "Data", 12), *self.two_columns(top=660, count=28)]
        order, _ = self.read([first, self.two_columns()])
        self.assertEqual(order[0], ["The", "Introduction", *self.LEFT[:28], "Data", *self.RIGHT[:28]])

    def test_a_reference_list_with_its_numbers_in_the_margin_is_read_by_column(self) -> None:
        def references(x: float, name: str) -> list[tuple[Any, ...]]:
            return [
                (x + 22, y, text, 8.5) if index % 5 else (x, y, f"[{index:02d}] {text}", 8.5)
                for index, (_, y, text, _) in enumerate(self.column(x, name, 740, 30))
            ]

        order, _ = self.read([references(60, "left") + references(288, "right")])
        self.assertEqual(order[0], [
            f"{name}{index:02d}" if index % 5 else f"[{index:02d}]" for name in ("left", "right") for index in range(30)
        ])

    def test_a_line_that_is_too_long_for_its_column_stays_in_it(self) -> None:
        lines = self.two_columns()
        x, y, text, size = lines[10]
        lines[10] = (x, y, text + " again", size)
        order, records = self.read([lines])
        self.assertEqual(order[0], self.LEFT + self.RIGHT)
        self.assertEqual(records[0]["layout_warnings"], [])

    @staticmethod
    def block(*lines: tuple[float, float, float]) -> dict[str, Any]:
        """A block with a full line of prose at each (left edge, right edge, top)."""
        text = "zones with a higher wage floor lose some jobs"
        return {
            "bbox": MODULE.word_box([{"bbox": [x0, y, x1, y + 10]} for x0, x1, y in lines]),
            "lines": [[{"text": text, "bbox": [x0, y, x1, y + 10]}] for x0, x1, y in lines],
        }

    def test_a_page_with_a_block_that_cannot_be_divided_is_reported_and_not_changed(self) -> None:
        left, right = (60, 295), (316, 550)
        rows = [self.block((*side, 100 + 20 * row)) for row in range(10) for side in (left, right)]
        # Poppler joined the last two lines across the gap between the columns.
        mixed = self.block(*((*side, 300 + 20 * row) for row in range(10) for side in (left, right)), (60, 550, 500))
        for blocks in ([mixed, *rows], [*rows, mixed]):
            lines = {id(block): block["lines"] for block in blocks}
            ordered, unclear = MODULE.read_by_column(blocks, lines, 305)
            self.assertEqual([id(block) for block in ordered], [id(block) for block in blocks])
            self.assertTrue(unclear)

    def test_paragraphs_that_alternate_between_the_columns_are_reported(self) -> None:
        paragraphs = [
            self.block(*((*side, 60 + 160 * part + 12 * line) for line in range(12)))
            for part in range(4) for side in ((60, 295), (316, 550))
        ]
        lines = {id(block): block["lines"] for block in paragraphs}
        self.assertEqual(MODULE.read_by_column(paragraphs, lines, 305), (paragraphs, True))
        in_order = paragraphs[::2] + paragraphs[1::2]
        self.assertEqual(MODULE.read_by_column(in_order, lines, 305), (in_order, False))

    def test_columns_in_the_right_order_stay_as_they_are(self) -> None:
        pages = [self.two_columns(count=50, leading=12)] * 2
        self.assertEqual(self.read(pages)[0], self.as_poppler_reads(pages))

    def test_the_rows_of_a_wide_table_stay_together(self) -> None:
        note = "Notes: Standard errors are clustered by state and stand in parentheses below each estimate of the effect."
        table = [
            (120, 750, "Table 1: Effects on employment and wages in all commuting zones"),
            *((x, 730 - 14 * row, f"{name}{row}") for row in range(6) for x, name in ((80, "row"), (250, "a"), (400, "b"))),
            (60, 640, note),
        ]
        (first, _), _ = self.read([[*table, *self.two_columns(top=600, count=25)], self.two_columns()])
        self.assertEqual(first[-50:], self.LEFT[:25] + self.RIGHT[:25])
        self.assertEqual(sorted(first[1:-51]), sorted(f"{name}{row}" for row in range(6) for name in ("row", "a", "b")))

    def test_full_cells_beside_a_wide_table_caption_are_not_moved(self) -> None:
        long = "Table 2: Definitions of the variables in the sample"
        # The third caption stands at the left margin, and the last one below the table.
        for x, y, caption in ((150, 750, long), (288, 750, "Table 2"), (60, 750, "Table 2"), (150, 280, long)):
            pages = [
                [(x, y, caption), *self.two_columns(top=720, count=20)], self.two_columns(), self.two_columns(),
            ]
            with self.subTest(x=x, y=y, caption=caption):
                order, records = self.read(pages)
                self.assertEqual(order[0], self.as_poppler_reads(pages)[0])
                self.assertTrue(any("out of order" in warning for warning in records[0]["layout_warnings"]))

    def test_the_caption_of_a_wide_figure_or_table_divides_a_page(self) -> None:
        # Two lines of each column above a wide figure, and two below it.
        parts = [*self.two_columns(top=740, count=2), (60, 500, "Figure 1: Wage growth"), *self.two_columns(top=460, count=2)]
        # The rows of a table with long cells, below a caption that is neither centered nor at the margin.
        table = [(100, 740, "Table 1: Variable definitions"), (60, 718, "Variable"), (316, 718, "Definition"), *self.two_columns(top=690, count=2)]
        pages = [self.two_columns(), self.two_columns(), parts, self.two_columns(), table]
        order, _ = self.read(pages)
        columns = [*self.LEFT[:2], *self.RIGHT[:2]]
        self.assertEqual(order[2], [*columns, "Figure", *columns])
        self.assertEqual(order[4], self.as_poppler_reads(pages)[4])

    def test_a_narrow_figure_does_not_divide_a_page(self) -> None:
        # The right column goes on beside the figure, with one blank line opposite its caption.
        page = [(60, 388, "Figure 1: Wages in all zones", 9.5), *self.column(60, "left", 366, 13)]
        page += [line for line in self.column(316, "right", 740, 30) if line[1] != 388]
        order, records = self.read([self.two_columns(), self.two_columns(), page])
        self.assertEqual(order[2], ["Figure", *self.LEFT[:13], *(name for name in self.RIGHT if name != "right16")])
        self.assertEqual(records[2]["layout_warnings"], [])

    def test_a_short_note_ends_a_wide_table(self) -> None:
        cells = [(x, 730 - 14 * row, f"{name}{row}") for row in range(6) for x, name in ((80, "row"), (250, "a"), (400, "b"))]
        for note in ("* p < .1, ** p < .05, *** p < .01", "Source: Census of firms."):
            table = [(60, 750, "Table 1: Means"), *cells, (60, 640, note)]
            pages = [[*table, *self.two_columns(top=600, count=25)], self.two_columns()]
            with self.subTest(note=note):
                self.assertNotEqual(self.as_poppler_reads(pages)[0][-50:], self.LEFT[:25] + self.RIGHT[:25])
                order, records = self.read(pages)
                self.assertEqual(order[0][-50:], self.LEFT[:25] + self.RIGHT[:25])
                self.assertEqual(records[0]["layout_warnings"], [])
        # Without a note, nothing says where the table ends.
        pages[0].remove((60, 640, note))
        order, records = self.read(pages)
        self.assertEqual(order[0], self.as_poppler_reads(pages)[0])
        self.assertTrue(any("out of order" in warning for warning in records[0]["layout_warnings"]))
        # Without a table above it, such a line is a part of its column.
        left = [*self.column(60, "left", 740, 14), (60, 410, "Source: Census of firms."), *self.column(60, "left", 380, 14)]
        right = [line for line in self.column(316, "right", 740, 30) if not 360 < line[1] < 460]
        order, _ = self.read([left + right, self.two_columns()])
        self.assertEqual(order[0][:29], [*self.LEFT[:14], "Source:", *self.LEFT[:14]])

    def test_a_caption_beside_the_other_column_belongs_to_a_narrow_table(self) -> None:
        left = [(60, 740, "Table 2: Sample", 9.5), *self.column(60, "left", 718, 29)]
        pages = [left + self.column(316, "right", 740, 30), self.two_columns()]
        self.assertEqual(self.read(pages)[0][0], ["Table", *self.LEFT[:29], *self.RIGHT])
        # On the last page the right column can end above a table in the left one.
        last = self.column(60, "left", 740, 20) + self.column(316, "right", 740, 20) + [(120, 280, "Table 2: Sample", 9.5)]
        self.assertEqual(self.read([self.two_columns(), last])[0][1], [*self.LEFT[:20], "Table", *self.RIGHT[:20]])

    def test_mixed_lines_below_a_table_with_long_cells_are_reported(self) -> None:
        cells = self.two_columns(top=720, count=40, leading=10)
        text = self.two_columns(top=300, count=13)
        pages = [[(150, 750, "Table 2: Definitions of the variables"), *cells, *text], self.two_columns()]
        order, records = self.read(pages)
        self.assertEqual(order[0], self.as_poppler_reads(pages)[0])
        self.assertTrue(any("out of order" in warning for warning in records[0]["layout_warnings"]))
        # Without a caption too, a page with only a few mixed lines is reported and not changed.
        pages = [[*self.two_columns(top=740, count=40, leading=10), *text], self.two_columns()]
        order, records = self.read(pages)
        self.assertEqual(order[0], self.as_poppler_reads(pages)[0])
        self.assertTrue(any("out of order" in warning for warning in records[0]["layout_warnings"]))

    def test_a_table_of_definitions_in_a_paper_with_one_column_is_not_moved(self) -> None:
        line = "sentence{:02d} compares zones on the two sides of a state border, where the wage floors differ and trends agree"
        prose = [(60, 740 - 22 * index, line.format(index), 9.5) for index in range(30)]
        definitions = self.two_columns(count=30)
        pages = [prose, prose, definitions]
        order, records = self.read(pages)
        self.assertEqual(order, self.as_poppler_reads(pages))
        self.assertEqual(records[2]["layout_warnings"], [])
        # Names that end early are a table also in a paper with two columns.
        names = [(60, 740 - 22 * index, f"name{index:02d} of the matched variables") for index in range(30)]
        pages = [self.two_columns(), self.two_columns(), names + self.column(316, "right", 740, 30)]
        self.assertEqual(self.read(pages)[0][2], self.as_poppler_reads(pages)[2])

    def test_whole_paragraphs_of_two_columns_are_put_in_order(self) -> None:
        def boxes(*runs: tuple[int, int, int]) -> list[list[float]]:
            """Lines of prose in the order in which they are read: left edge, first row, number of rows."""
            return [[x, 100 + 12 * row, x + 230, 110 + 12 * row] for x, first, count in runs for row in range(first, first + count)]

        for runs, expected in (
            # Back to the left column, above the end of what was read in the right one.
            (((60, 0, 12), (316, 0, 28), (60, 12, 15), (316, 28, 16)), True),
            # One column after the other, and the same again below a wide figure.
            (((60, 0, 30), (316, 0, 30)), False), (((60, 0, 10), (316, 0, 10), (60, 25, 10), (316, 25, 10)), False),
            # The names of two authors, and the cells of a table with long texts.
            (((60, 0, 1), (316, 0, 2), (60, 1, 1), (316, 2, 1)), False), (((60, 0, 4), (316, 0, 5), (60, 5, 4), (316, 5, 3)), False),
        ):
            with self.subTest(runs=runs):
                self.assertEqual(MODULE.paragraphs_alternate(boxes(*runs), 306), expected)

    def test_the_few_lines_beside_a_figure_are_read_by_column(self) -> None:
        for count in (2, 4, 8):
            pages = [self.two_columns(), self.two_columns(), self.two_columns(), self.two_columns(count=count)]
            with self.subTest(count=count):
                self.assertNotEqual(self.as_poppler_reads(pages)[3], self.LEFT[:count] + self.RIGHT[:count])
                order, records = self.read(pages)
                self.assertEqual(order[3], self.LEFT[:count] + self.RIGHT[:count])
                self.assertEqual(records[3]["layout_warnings"], [])

    @staticmethod
    def words(*items: tuple[str, float, float]) -> list[dict[str, Any]]:
        return [{"text": text, "bbox": [x0, 100, x1, 110]} for text, x0, x1 in items]

    def test_a_line_that_holds_both_columns_is_divided_at_the_gap(self) -> None:
        divided = [
            [("employment falls", 60, 297), ("in zones", 307, 540)],
            [("融资约束的影响", 60, 301), ("企业投资", 306, 540)],
            [("提高一个标准差，", 60, 308), ("企业投资", 311, 540)],  # The comma hangs into the gap.
        ]
        for left, right in divided:
            with self.subTest(left=left):
                halves = MODULE.halves(self.words(left, right), 305)
                self.assertEqual([[word["text"] for word in half] for half in halves], [[left[0]], [right[0]]])
        # The space beside a digit in a Chinese line, and a word space, do not separate two columns.
        for line in ([("本文基于第", 60, 302), ("3", 305.6, 311)], [("employment", 60, 303), ("falls", 307, 540)]):
            with self.subTest(line=line):
                self.assertIsNone(MODULE.halves(self.words(*line), 305))

    def test_an_equation_and_its_number_stay_together(self) -> None:
        number, equation, text, note = (
            {"bbox": box} for box in ([280, 114, 295, 126], [90, 115, 220, 135], [60, 100, 295, 112], [60, 140, 295, 152])
        )
        self.assertEqual(MODULE.printed_order([number, note, equation, text]), [text, equation, number, note])

    def test_widely_spaced_columns_in_chinese_are_read_one_after_the_other(self) -> None:
        text = "本文利用城市层面的指数与企业数据，考察融资约束"

        def lines(count: int) -> list[tuple[Any, ...]]:
            return [(x, 740 - 24 * index, f"{name}{index:02d}{text}", 9) for index in range(count)
                    for x, name in ((60, "左"), (316, "右"))]

        # The title of a Chinese table stands above it, so the lines above the title are text.
        table = [(230, 340, "表 1 主要变量的描述性统计", 9), (230, 320, "变量", 9), (400, 320, "均值", 9)]
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "chinese.pdf"
            make_unicode_pdf(pdf, [lines(28), [*lines(16), *table]])
            _, blocks, _ = MODULE.parse_bbox_layout(pdf, Path(tmp), "SRC-01")
        for page, count in ((1, 28), (2, 16)):
            found = re.findall(
                r"[左右]\d\d", "".join(block["raw_text"].replace(" ", "") for block in blocks if block["page"] == page),
            )
            self.assertEqual(found, [f"{name}{index:02d}" for name in "左右" for index in range(count)])


class ManuscriptGuardTests(unittest.TestCase):
    def test_a_page_whose_fonts_name_no_characters_is_found(self) -> None:
        nonsense = ["(cid:1234)", "(cid:77)", "(cid:3100)"] * 10
        glyphs = {1: nonsense, 2: ["数", "字"] * 10, 3: ["(cid:77)"] * 10}
        printed = {1: f"{chr(1234)}M{chr(3100)}" * 10, 2: "数字" * 10, 3: "M" * 10}
        self.assertEqual(MODULE.pages_without_unicode(glyphs, printed), {1, 3})
        # Older English papers: Poppler reads these codes.
        self.assertEqual(MODULE.pages_without_unicode({1: ["(cid:12)", *"ice"] * 10}, {1: "office" * 10}), set())
        # Older Korean papers: Poppler reads the character map, and pdfplumber does not.
        self.assertEqual(MODULE.pages_without_unicode({**glyphs, 1: nonsense}, {**printed, 1: "농업 생산" * 10}), set())

    def test_the_script_of_a_page_is_compared_with_the_ocr_language(self) -> None:
        def tesseract(script: str, confidence: int) -> Any:
            table = f"level\tconf\ttext\n1\t-1\t\n5\t{confidence}\tword\n"
            return lambda command, **_: mock.Mock(stdout=f"Script: {script}\n" if "0" in command else table)

        for script, confidence, language, expected in (
            ("Han", 30, "eng", "Han"), ("Han", 30, "chi_sim+eng", None), ("Japanese", 30, "jpn_vert", None),
            ("Korean", 30, "chi_sim", "Korean"), ("Latin", 30, "eng", None),
            # The script was mistaken: English OCR is sure of its reading.
            ("Han", 92, "eng", None), ("Arabic", 55, "eng", None),
        ):
            with self.subTest(script=script, language=language), \
                    mock.patch.object(MODULE, "run", side_effect=tesseract(script, confidence)):
                self.assertEqual(MODULE.unread_script(Path("page.png"), language), expected)
        with mock.patch.object(MODULE, "run", side_effect=MODULE.IngestionError("too few characters")):
            self.assertIsNone(MODULE.unread_script(Path("page.png"), "eng"))

    def test_installed_ocr_languages_are_read_from_tesseract(self) -> None:
        listing = mock.Mock(stdout='List of available languages in "/data/" (2):\nchi_sim\nscript/HanS\n', stderr="")
        with mock.patch.object(MODULE, "run", return_value=listing):
            self.assertEqual(MODULE.installed_ocr_languages(), ["chi_sim", "script/HanS"])


class PdfPageGeometryTests(unittest.TestCase):
    def test_boxes_are_clipped_to_the_page_and_offpage_boxes_are_dropped(self) -> None:
        self.assertEqual(MODULE.clamp_bbox([500.0, 10.0, 615.13, 20.0], 612.0, 792.0), [500.0, 10.0, 612.0, 20.0])
        self.assertEqual(MODULE.clamp_bbox([-3.0, -1.0, 40.0, 20.0], 612.0, 792.0), [0.0, 0.0, 40.0, 20.0])
        self.assertIsNone(MODULE.clamp_bbox([640.0, 10.0, 700.0, 20.0], 612.0, 792.0))

    def test_page_rotation_is_read_per_page_from_pdfinfo(self) -> None:
        output = "Pages:  3\nPage    1 size: 612 x 792 pts\nPage    1 rot:   0\nPage    2 rot:   90\nPage    3 rot:   -90\n"
        completed = subprocess.CompletedProcess(["pdfinfo"], 0, stdout=output, stderr="")
        with mock.patch.object(MODULE, "run", return_value=completed):
            self.assertEqual(MODULE.page_rotations(Path("x.pdf"), 3), {1: 0, 2: 90, 3: 270})


class PdfObjectRegionTests(unittest.TestCase):
    @staticmethod
    def block(
        identifier: str, kind: str, bbox: list[float], text: str,
    ) -> dict[str, object]:
        return {
            "id": identifier, "kind": kind, "bbox": bbox, "raw_text": text,
            "page_width": 612.0, "page_height": 792.0,
        }

    def test_caption_above_figure_includes_plot_note_and_excludes_following_prose(self) -> None:
        caption = self.block("caption", "caption_figure", [100, 70, 510, 84], "Figure 1: Results")
        rows = [
            caption,
            self.block("label", "paragraph", [85, 110, 525, 315], "Panel labels"),
            self.block(
                "note", "paragraph", [72, 335, 540, 390],
                "Note: The lines show estimates and the shaded areas show confidence intervals.",
            ),
            self.block(
                "prose", "paragraph", [72, 430, 540, 520],
                "This paragraph begins the manuscript discussion after the exhibit and should not be included "
                "in a crop of the figure because it is ordinary body prose rather than an exhibit note.",
            ),
        ]
        graphics = [{"kind": "rect", "bbox": [82, 102, 530, 326]}]
        bbox = MODULE.region_from_caption(caption, "figure", rows, graphics)
        self.assertLessEqual(bbox[0], 72)
        self.assertLessEqual(bbox[1], 70)
        self.assertGreaterEqual(bbox[2], 540)
        self.assertGreaterEqual(bbox[3], 390)
        self.assertLess(bbox[3], 430)

    def test_caption_below_figure_uses_graphic_above_and_keeps_following_note(self) -> None:
        caption = self.block("caption", "caption_figure", [150, 430, 462, 444], "Figure 2: Dynamics")
        rows = [
            self.block(
                "prose", "paragraph", [72, 60, 540, 155],
                "This paragraph precedes the exhibit and contains enough ordinary prose to be recognized as "
                "manuscript text that should remain outside the resulting figure crop.",
            ),
            self.block("label", "paragraph", [105, 205, 505, 400], "Chart labels"),
            caption,
            self.block("note", "paragraph", [72, 458, 540, 490], "Source: Authors' calculations."),
        ]
        graphics = [{"kind": "image", "bbox": [95, 190, 515, 412]}]
        bbox = MODULE.region_from_caption(caption, "figure", rows, graphics)
        self.assertGreater(bbox[1], 155)
        self.assertLessEqual(bbox[1], 190)
        self.assertGreaterEqual(bbox[3], 490)

    def test_a_caption_in_two_languages_between_two_plots_belongs_to_the_nearer_one(self) -> None:
        def row(name: str, kind: str, top: float, text: str) -> dict[str, Any]:
            return self.block(name, kind, [150, top, 450, top + 10], text)

        rows = [
            row("ja-1", "caption_figure", 384, "図1 賃金の推移"), row("en-1", "caption_figure", 396, "Figure 1 Wages over time"),
            row("note", "paragraph", 408, "Note: All values in thousands."),
            row("ja-2", "caption_figure", 724, "図2 雇用の推移"), row("en-2", "caption_figure", 736, "Figure 2 Employment"),
        ]
        graphics = [{"kind": "image", "bbox": [100, top, 500, top + 290]} for top in (90, 430)]
        for below, above in MODULE.translated_captions(rows):
            below["kind"], below["translates"] = "paragraph", above["id"]
        first, second = (MODULE.region_from_caption(rows[index], "figure", rows, graphics) for index in (0, 3))
        self.assertEqual((first[1], first[3]), (86, 422))  # The plot, both captions, and the note.
        self.assertEqual(second[3], 750)
        self.assertGreaterEqual(second[1], 404)  # Not the first plot, nor its captions.
        # The captions stand as close to the other plot, which has a caption of its own.
        for shift in (6, 4):
            rows = [row(name, kind, top, text) for name, kind, top, text in (
                ("ja-1", "caption_figure", 384 + shift, "図1 賃金の推移"), ("en-1", "caption_figure", 404 + shift, "Figure 1 Wages over time"),
                ("ja-2", "caption_figure", 724 + shift, "図2 雇用の推移"), ("en-2", "caption_figure", 744 + shift, "Figure 2 Employment"),
            )]
            for below, above in MODULE.translated_captions(rows):
                below["kind"], below["translates"] = "paragraph", above["id"]
            self.assertEqual(MODULE.region_from_caption(rows[0], "figure", rows, graphics)[1], 86)

    def test_a_note_in_the_other_column_does_not_move_a_figure(self) -> None:
        caption = self.block("caption", "caption_figure", [60, 407, 270, 419], "Figure 2: Wages")
        note = self.block("note", "paragraph", [316, 409, 540, 421], "Note: Robust standard errors.")
        graphics = [{"kind": "image", "bbox": [60, top, 280, top + 290]} for top in (90, 430)]
        self.assertGreater(MODULE.region_from_caption(caption, "figure", [caption, note], graphics)[1], 400)

    def test_adjacent_captioned_tables_expand_to_cells_without_overlapping(self) -> None:
        first = self.block("caption-1", "caption_table", [180, 90, 430, 104], "Table 1: First")
        second = self.block("caption-2", "caption_table", [180, 390, 430, 404], "Table 2: Second")
        rows = [
            first,
            self.block("first-cells", "paragraph", [70, 125, 542, 300], "Variable values"),
            self.block("first-note", "paragraph", [72, 320, 540, 360], "Robust standard errors in parentheses"),
            second,
            self.block("second-cells", "paragraph", [68, 425, 544, 650], "Variable values"),
        ]
        first_bbox = MODULE.region_from_caption(first, "table", rows)
        second_bbox = MODULE.region_from_caption(second, "table", rows)
        self.assertLessEqual(first_bbox[0], 70)
        self.assertGreaterEqual(first_bbox[2], 542)
        self.assertLess(first_bbox[3], second_bbox[1])

    def test_detector_failures_are_preserved_as_bounded_warnings(self) -> None:
        with mock.patch("pdfplumber.open", side_effect=RuntimeError("synthetic parser failure")):
            tables, table_warnings = MODULE.table_candidates(Path("synthetic.pdf"))
            graphics, graphic_warnings = MODULE.page_graphic_candidates(Path("synthetic.pdf"))
        self.assertEqual(tables, {})
        self.assertEqual(graphics, {})
        self.assertTrue(any("table-grid detector failed" in warning for warning in table_warnings))
        self.assertTrue(any("graphic-extent detector failed" in warning for warning in graphic_warnings))


@unittest.skipUnless(
    compatible_pdf_runtime(),
    "compatible requirements-core.txt environment and Poppler commands are required for PDF integration tests",
)
class PdfIngestionTests(unittest.TestCase):
    def run_cli(
        self, *arguments: str, check: bool = True, cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        if cwd is not None:
            return subprocess.run(
                pdf_cli_command(*arguments), text=True, capture_output=True,
                check=check, cwd=cwd, env=environment,
            )
        with tempfile.TemporaryDirectory() as execution_directory:
            return subprocess.run(
                pdf_cli_command(*arguments), text=True, capture_output=True,
                check=check, cwd=execution_directory, env=environment,
            )

    def ingest(self, pdf: Path, review: Path, *extra: str, source_id: str = "SRC-01") -> Path:
        backend = () if "--semantic-backend" in extra else ("--semantic-backend", "none")
        self.run_cli(
            "ingest", str(pdf), str(review), "--review-id", "PDF-TEST",
            "--source-id", source_id, "--ocr", "never", "--dpi", "150", *backend, *extra,
        )
        return package(review, source_id)

    def test_clean_runs_are_deterministic_and_same_request_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "synthetic.pdf"
            make_pdf(pdf)
            first = self.ingest(pdf, root / "review-a")
            second = self.ingest(pdf, root / "review-b")
            self.assertEqual((first / "ingestion.json").read_bytes(), (second / "ingestion.json").read_bytes())
            self.assertEqual(
                (first / "source-manifest.generated.json").read_bytes(),
                (second / "source-manifest.generated.json").read_bytes(),
            )
            before = (first / "ingestion.json").read_bytes()
            result = self.run_cli(
                "ingest", str(pdf), str(root / "review-a"), "--review-id", "PDF-TEST",
                "--source-id", "SRC-01", "--ocr", "never", "--dpi", "150",
                "--semantic-backend", "none",
            )
            self.assertIn("already current", result.stdout)
            self.assertEqual((first / "ingestion.json").read_bytes(), before)

    def test_overfull_text_and_landscape_pages_ingest_with_layout_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "layout.pdf"
            make_layout_pdf(pdf)
            output = self.ingest(pdf, root / "review")
            self.assertEqual(self.run_cli("check", str(output)).returncode, 0)
            manifest = json.loads((output / "ingestion.json").read_text())
            portrait, landscape = manifest["pages"]
            self.assertEqual((portrait["width_points"], portrait["height_points"]), (612, 792))
            self.assertEqual((landscape["width_points"], landscape["height_points"]), (792, 612))
            portrait_warnings = " ".join(portrait["warnings"])
            self.assertIn("extend past the page edge and were clipped", portrait_warnings)
            self.assertIn("rotated 90 degrees", " ".join(landscape["warnings"]))
            for row in manifest["blocks"]:
                width = manifest["pages"][row["page"] - 1]["width_points"]
                height = manifest["pages"][row["page"] - 1]["height_points"]
                x0, y0, x1, y1 = row["bbox"]
                self.assertTrue(0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height, row)
            markdown = (output / "manuscript.md").read_text()
            self.assertIn("Municipality", markdown)
            self.assertIn("Landscape estimates by cohort", markdown)
            landscape_blocks = [row for row in manifest["blocks"] if row["page"] == 2]
            caption = next(row for row in landscape_blocks if "Landscape estimates" in row["raw_text"])
            # Upright text on the displayed landscape page runs left to right near the top.
            self.assertLess(caption["bbox"][1], 150)
            self.assertGreater(caption["bbox"][2] - caption["bbox"][0], caption["bbox"][3] - caption["bbox"][1])

    def test_bundled_demo_paper_ingests_end_to_end(self) -> None:
        demo = ROOT / "docs" / "sample-review" / "demo-paper.pdf"
        if not demo.is_file():
            self.skipTest("docs/sample-review/demo-paper.pdf is not present in this checkout")
        with tempfile.TemporaryDirectory() as tmp:
            output = self.ingest(demo, Path(tmp) / "review")
            self.assertEqual(self.run_cli("check", str(output)).returncode, 0)
            manifest = json.loads((output / "ingestion.json").read_text())
            warnings = " ".join(" ".join(page["warnings"]) for page in manifest["pages"])
            self.assertIn("extend past the page edge", warnings)
            self.assertIn("Municipality", (output / "manuscript.md").read_text())

    def test_current_ingestion_generates_exactly_one_authenticated_scope_anchor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review)
            ingestion = json.loads((current / "ingestion.json").read_text(encoding="utf-8"))
            generated = json.loads(
                (current / "source-manifest.generated.json").read_text(encoding="utf-8")
            )
            markdown_text = (current / "manuscript.md").read_text(encoding="utf-8")
            markdown_bytes = markdown_text.encode("utf-8")

            scope_anchors = [
                row for row in generated["anchors"] if row.get("kind") == "scope"
            ]
            self.assertEqual(len(generated["anchors"]), len(ingestion["blocks"]) + 1)
            self.assertEqual(len(scope_anchors), 1)
            scope = scope_anchors[0]
            self.assertEqual(
                scope["id"],
                MODULE.source_anchor_id("SRC-01", len(ingestion["blocks"]) + 1),
            )
            self.assertEqual(scope["source_id"], "SRC-01")
            self.assertEqual(
                (scope["start_char"], scope["end_char"]),
                (0, len(markdown_text)),
            )
            self.assertEqual(scope["content_sha256"], MODULE.sha256_bytes(markdown_bytes))
            self.assertEqual(scope["content_sha256"], ingestion["markdown"]["sha256"])
            checked = self.run_cli("check", str(current), check=False)
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_scope_anchor_tampering_and_duplicate_scope_are_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review)
            generated_path = current / "source-manifest.generated.json"
            original = json.loads(generated_path.read_text(encoding="utf-8"))

            def duplicate_scope(value: dict[str, Any]) -> None:
                value["anchors"][0]["kind"] = "scope"

            def change_block_kind(value: dict[str, Any]) -> None:
                value["anchors"][0]["kind"] = "figure"

            def change_scope_identity(value: dict[str, Any]) -> None:
                value["anchors"][-1]["source_id"] = "SRC-99"

            def change_scope_span(value: dict[str, Any]) -> None:
                value["anchors"][-1]["end_char"] -= 1

            def change_scope_hash(value: dict[str, Any]) -> None:
                value["anchors"][-1]["content_sha256"] = "0" * 64

            cases = (
                ("duplicate scope", duplicate_scope, "exactly one scope anchor"),
                ("block kind", change_block_kind, "kind differs from its canonical block"),
                ("scope identity", change_scope_identity, "scope anchor differs"),
                ("scope span", change_scope_span, "scope anchor differs"),
                ("scope hash", change_scope_hash, "scope anchor differs"),
            )
            for label, mutate, expected in cases:
                with self.subTest(label=label):
                    tampered = json.loads(json.dumps(original))
                    mutate(tampered)
                    generated_path.write_bytes(MODULE.canonical_json(tampered))
                    checked = self.run_cli("check", str(current), check=False)
                    self.assertNotEqual(checked.returncode, 0)
                    self.assertIn(expected, checked.stderr)
            generated_path.write_bytes(MODULE.canonical_json(original))
            checked = self.run_cli("check", str(current), check=False)
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_legacy_block_only_generated_manifest_remains_verifiable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review)
            generated_path = current / "source-manifest.generated.json"
            generated = json.loads(generated_path.read_text(encoding="utf-8"))
            removed = generated["anchors"].pop()
            self.assertEqual(removed["kind"], "scope")
            self.assertFalse(any(row["kind"] == "scope" for row in generated["anchors"]))
            generated_path.write_bytes(MODULE.canonical_json(generated))

            checked = self.run_cli("check", str(current), check=False)
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_changed_configuration_requires_force_and_changes_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review)
            before = json.loads((current / "ingestion.json").read_text())
            self.assertEqual(before["configuration"]["ocr_language"], "eng")
            refused = self.run_cli(
                "ingest", str(pdf), str(review), "--review-id", "PDF-TEST", "--source-id", "SRC-01",
                "--ocr", "never", "--dpi", "200", check=False,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("differs", refused.stderr)
            self.run_cli(
                "ingest", str(pdf), str(review), "--review-id", "PDF-TEST", "--source-id", "SRC-01",
                "--ocr", "never", "--dpi", "200", "--force",
            )
            after = json.loads((current / "ingestion.json").read_text())
            self.assertNotEqual(before["pipeline_fingerprint"], after["pipeline_fingerprint"])
            self.assertEqual(after["configuration"]["dpi"], 200)

    def test_ocr_selected_text_drives_markdown_and_native_alternative_is_preserved(self) -> None:
        pages = [{"page": 1, "width": 612.0, "height": 792.0}]
        native = [{
            "id": "SRC-01-PDF-B0001", "page": 1, "bbox": [72, 72, 300, 100],
            "kind": "paragraph", "raw_text": "BROKEN NATIVE", "confidence": "low",
        }]
        markdown, blocks = MODULE.build_markdown(pages, native, {1: ("OCR SELECTED TEXT", "ocr")}, "SRC-01")
        self.assertIn("OCR SELECTED TEXT", markdown)
        self.assertNotIn("BROKEN NATIVE", markdown)
        self.assertEqual(blocks[0]["kind"], "ocr_text")
        self.assertTrue(blocks[0]["id"].startswith("SRC-01-PDF-B"))

    def test_tampering_and_structural_corruption_are_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review)
            checks: list[tuple[Path, str]] = [
                (current / "manuscript.md", "Markdown hash mismatch"),
                (current / "renders/page-0001.png", "page 1 render hash mismatch"),
            ]
            manifest = json.loads((current / "ingestion.json").read_text())
            table = manifest["tables"][0]
            checks.append((review / table["transcription"]["markdown_path"], "candidate Markdown hash mismatch"))
            for path, expected in checks:
                original = path.read_bytes()
                path.write_bytes(original + b"tamper")
                result = self.run_cli("check", str(current), check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stderr)
                path.write_bytes(original)
            manifest["blocks"][0]["bbox"] = [0, 0, 9999, 9999]
            (current / "ingestion.json").write_text(json.dumps(manifest), encoding="utf-8")
            result = self.run_cli("check", str(current), check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("out-of-page bounds", result.stderr)

    def test_multiple_sources_use_disjoint_defaults_ids_and_roles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first_pdf, second_pdf, review = root / "paper.pdf", root / "appendix.pdf", root / "review"
            make_pdf(first_pdf)
            make_pdf(second_pdf)
            first = self.ingest(first_pdf, review, source_id="SRC-01")
            second = self.ingest(second_pdf, review, "--role", "appendix", source_id="SRC-02")
            self.assertNotEqual(first, second)
            first_manifest = json.loads((first / "ingestion.json").read_text())
            second_manifest = json.loads((second / "ingestion.json").read_text())
            self.assertTrue(all(row["id"].startswith("SRC-01-") for row in first_manifest["blocks"]))
            self.assertTrue(all(row["id"].startswith("SRC-02-") for row in second_manifest["blocks"]))
            first_source = json.loads((first / "source-manifest.generated.json").read_text())
            second_source = json.loads((second / "source-manifest.generated.json").read_text())
            self.assertEqual(first_source["sources"][0]["role"], "manuscript")
            self.assertEqual(second_source["sources"][0]["role"], "appendix")
            self.assertTrue(set(row["id"] for row in first_source["anchors"]).isdisjoint(
                row["id"] for row in second_source["anchors"]
            ))
            self.assertEqual(self.run_cli("check", str(first)).returncode, 0)
            self.assertEqual(self.run_cli("check", str(second)).returncode, 0)

    def test_blank_page_boundary_cwd_guard_and_nonexecuting_safety_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review, execution = root / "hybrid.pdf", root / "review", root / "execution"
            execution.mkdir()
            guard = execution / "must-survive.txt"
            guard.write_text("guard", encoding="utf-8")
            make_pdf(pdf, blank_second_page=True, active_content=True)
            before = sorted(path.name for path in execution.iterdir())
            self.run_cli(
                "ingest", str(pdf), str(review), "--review-id", "PDF-TEST", "--source-id", "SRC-01",
                "--ocr", "never", "--dpi", "150", cwd=execution,
            )
            self.assertEqual(sorted(path.name for path in execution.iterdir()), before)
            self.assertEqual(guard.read_text(), "guard")
            manifest = json.loads((package(review) / "ingestion.json").read_text())
            self.assertEqual(manifest["pages"][1]["status"], "bounded")
            self.assertEqual(manifest["quality"]["status"], "bounded")
            warnings = " ".join(manifest["quality"]["warnings"])
            self.assertIn("JavaScript", warnings)
            self.assertIn("embedded files", warnings)
            self.assertIn("document OpenAction", warnings)
            self.assertIn("page actions on pages 1-2", warnings)
            self.assertIn("annotation actions on pages 1-2", warnings)
            self.assertNotIn("annotation actions on page 1;", warnings)

    def test_unsafe_output_and_optional_markitdown_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "synthetic.pdf"
            make_pdf(pdf)
            result = self.run_cli(
                "ingest", str(pdf), str(root / "review"), "--review-id", "PDF-SAFE",
                "--output", "../escape", check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("safe and relative", result.stderr)
            if not markitdown_is_ready():
                result = self.run_cli(
                    "ingest", str(pdf), str(root / "review-2"), "--review-id", "PDF-MARKITDOWN",
                    "--markitdown-proposal", check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertRegex(
                    result.stderr,
                    r"(?:optional backend markitdown is (?:unavailable|unsupported)|"
                    r"--markitdown-proposal requires the local markitdown command)",
                )
        self.assertIn("network: forbidden by default", self.run_cli("doctor").stdout)

    @unittest.skipUnless(
        markitdown_is_ready(),
        "the pinned MarkItDown package and its command are not both installed in this runtime",
    )
    def test_pinned_markitdown_proposal_is_non_authoritative_and_verifiable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review, "--markitdown-proposal")
            manifest = json.loads((current / "ingestion.json").read_text(encoding="utf-8"))
            proposal = manifest["proposal"]
            self.assertEqual(proposal["engine"], "markitdown")
            self.assertFalse(proposal["authoritative"])
            self.assertTrue((current / "proposals/markitdown.md").is_file())
            checked = self.run_cli("check", str(current), check=False)
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_mathpix_requires_two_explicit_authorizations_before_credentials_or_network(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "synthetic.pdf"
            make_pdf(pdf)
            missing_upload = self.run_cli(
                "ingest", str(pdf), str(root / "review-a"), "--review-id", "PDF-MATHPIX",
                "--semantic-backend", "none", "--mathpix", check=False,
            )
            self.assertNotEqual(missing_upload.returncode, 0)
            self.assertIn("--authorize-external-upload mathpix", missing_upload.stderr)
            missing_retention = self.run_cli(
                "ingest", str(pdf), str(root / "review-b"), "--review-id", "PDF-MATHPIX",
                "--semantic-backend", "none", "--mathpix",
                "--authorize-external-upload", "mathpix", check=False,
            )
            self.assertNotEqual(missing_retention.returncode, 0)
            self.assertIn("--accept-mathpix-retention", missing_retention.stderr)

    def test_legacy_v01_package_remains_verifiable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review, "--semantic-backend", "none")
            manifest = json.loads((current / "ingestion.json").read_text())
            manifest["schema_version"] = "0.1"
            manifest.pop("detector_contract")
            manifest.pop("proposals")
            manifest.pop("reconciliation")
            manifest["toolchain"].pop("semantic_backends")
            manifest["configuration"] = {
                key: manifest["configuration"][key]
                for key in ("dpi", "ocr", "max_pages", "max_bytes", "markitdown_proposal", "network_services")
            }
            manifest["pipeline_fingerprint"] = MODULE.pipeline_fingerprint(
                {
                    **manifest["configuration"], "source_id": manifest["source_id"],
                    "source_role": manifest["source_role"],
                },
                manifest["toolchain"], pipeline_version="0.1",
            )
            ingestion_bytes = MODULE.canonical_json(manifest)
            (current / "ingestion.json").write_bytes(ingestion_bytes)
            generated = json.loads((current / "source-manifest.generated.json").read_text())
            scope = generated["anchors"].pop()
            self.assertEqual(scope["kind"], "scope")
            self.assertFalse(any(row["kind"] == "scope" for row in generated["anchors"]))
            extraction = generated["sources"][0]["extraction"]
            extraction["ingestion_manifest_sha256"] = MODULE.sha256_bytes(ingestion_bytes)
            extraction["pipeline_fingerprint"] = manifest["pipeline_fingerprint"]
            (current / "source-manifest.generated.json").write_bytes(MODULE.canonical_json(generated))
            result = self.run_cli("check", str(current), check=False)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_legacy_v02_package_remains_verifiable_without_detector_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review, "--semantic-backend", "none")
            manifest = json.loads((current / "ingestion.json").read_text())
            manifest["schema_version"] = "0.2"
            manifest.pop("detector_contract")
            manifest["pipeline_fingerprint"] = MODULE.pipeline_fingerprint(
                {
                    **manifest["configuration"], "source_id": manifest["source_id"],
                    "source_role": manifest["source_role"],
                },
                manifest["toolchain"], pipeline_version="0.2",
            )
            ingestion_bytes = MODULE.canonical_json(manifest)
            (current / "ingestion.json").write_bytes(ingestion_bytes)
            generated = json.loads((current / "source-manifest.generated.json").read_text())
            extraction = generated["sources"][0]["extraction"]
            extraction["ingestion_manifest_sha256"] = MODULE.sha256_bytes(ingestion_bytes)
            extraction["pipeline_fingerprint"] = manifest["pipeline_fingerprint"]
            (current / "source-manifest.generated.json").write_bytes(MODULE.canonical_json(generated))
            result = self.run_cli("check", str(current), check=False)
            self.assertEqual(result.returncode, 0, result.stderr)

    def manifest(self, output: Path) -> dict[str, Any]:
        self.assertEqual(self.run_cli("check", str(output)).returncode, 0)
        return json.loads((output / "ingestion.json").read_text())

    def test_legacy_v03_package_remains_verifiable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf, review = root / "synthetic.pdf", root / "review"
            make_pdf(pdf)
            current = self.ingest(pdf, review)
            manifest = json.loads((current / "ingestion.json").read_text())
            manifest["schema_version"] = "0.3"
            for page in manifest["pages"]:
                page.pop("unreadable_glyphs")
                page.pop("margin_line_numbers")
            manifest["detector_contract"] = {"version": "1", "source_sha256": "0" * 64}
            manifest["pipeline_fingerprint"] = MODULE.pipeline_fingerprint(
                {
                    **manifest["configuration"], "source_id": manifest["source_id"],
                    "source_role": manifest["source_role"],
                },
                manifest["toolchain"], pipeline_version="0.3", detector_contract=manifest["detector_contract"],
            )
            ingestion_bytes = MODULE.canonical_json(manifest)
            (current / "ingestion.json").write_bytes(ingestion_bytes)
            generated = json.loads((current / "source-manifest.generated.json").read_text())
            extraction = generated["sources"][0]["extraction"]
            extraction["ingestion_manifest_sha256"] = MODULE.sha256_bytes(ingestion_bytes)
            extraction["pipeline_fingerprint"] = manifest["pipeline_fingerprint"]
            (current / "source-manifest.generated.json").write_bytes(MODULE.canonical_json(generated))
            result = self.run_cli("check", str(current), check=False)
            self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
    def test_ocr_page_keeps_its_figure_and_equation(self) -> None:
        # The objects used to name native blocks that OCR text had replaced,
        # and the whole ingestion was discarded.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "synthetic.pdf"
            make_pdf(pdf)
            manifest = self.manifest(self.ingest(pdf, root / "review", "--ocr", "always"))
            self.assertEqual([row["kind"] for row in manifest["blocks"]], ["ocr_text"])
            block = manifest["blocks"][0]["id"]
            self.assertEqual([row["transcription"]["caption_block_id"] for row in manifest["figures"]], [block])
            self.assertEqual([row["transcription"]["block_id"] for row in manifest["equations"]], [block])

    PROSE = (
        "We estimate the effect of the minimum wage on employment using a panel",
        "of counties. The identifying assumption is that treated and control",
        "counties would have followed parallel trends absent the policy change.",
    )

    def unreadable_page(self, root: Path, symbol: str, *extra: str) -> dict[str, Any]:
        pdf = root / "glyph.pdf"
        lines = [(72, 700 - 14 * index, text) for index, text in enumerate(self.PROSE)]
        make_text_pdf(pdf, [([*lines, (72, 640, "The coefficient ~ measures the effect of the policy.")], "")], symbol)
        return self.manifest(self.ingest(pdf, root / "review", *extra))

    def test_bracket_pieces_do_not_replace_the_native_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            page = self.unreadable_page(Path(tmp), "\uf8ee", "--ocr", "auto")["pages"][0]
            self.assertEqual(page["text_method"], "pdf_text_layer")
            self.assertEqual(page["private_use_character_count"], 0)
            self.assertEqual(page["unreadable_glyphs"], [])
            self.assertEqual(page["warnings"], [])

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
    def test_one_unreadable_glyph_keeps_native_text_with_ocr_beside_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = self.unreadable_page(root, "\uf062", "--ocr", "auto")
            page = manifest["pages"][0]
            self.assertEqual(page["text_method"], "pdf_text_layer")
            markdown = (package(root / "review") / "manuscript.md").read_text()
            self.assertIn(self.PROSE[0], markdown)
            self.assertNotIn(MODULE.GLYPH_PLACEHOLDER, markdown)
            self.assertEqual(len(page["unreadable_glyphs"]), 1)
            row = page["unreadable_glyphs"][0]
            self.assertEqual(row["glyphs"][0]["codepoint"], "U+F062")
            self.assertIn("measures the effect", row["ocr_text"])
            block = next(block for block in manifest["blocks"] if block["id"] == row["block_id"])
            self.assertEqual(block["confidence"], "low")
            self.assertTrue(any("measures the effect" in warning for warning in page["warnings"]))
            self.assertTrue(
                list((package(root / "review") / "pages").glob("*.ocr.txt")), "the OCR text is kept for comparison",
            )

    def test_symbol_dropped_from_the_text_layer_is_recorded_where_it_stood(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = self.unreadable_page(root, "\x0f", "--ocr", "auto")
            page = manifest["pages"][0]
            self.assertEqual(page["text_method"], "pdf_text_layer")
            self.assertEqual(len(page["unreadable_glyphs"]), 1)
            row = page["unreadable_glyphs"][0]
            self.assertEqual(row["text"], "The coefficient \u25a1 measures the effect of the policy.")
            self.assertEqual(row["glyphs"], [{"codepoint": "U+000F", "likely": None}])
            self.assertTrue(any("check the page render before quoting" in warning for warning in page["warnings"]))
            packet = json.loads((package(root / "review") / "reconciliation" / "page-packets.json").read_text())["pages"][0]
            self.assertIn("suspicious_glyphs", packet["routing_reasons"])

    def test_the_invisible_mark_of_indesign_is_not_a_lost_symbol(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "note.pdf"
            make_text_pdf(pdf, [([(72, 700, "Note: ~Each point is an estimate.")], "")], "\u200c\x07")
            pages, blocks, _ = MODULE.parse_bbox_layout(pdf, Path(tmp), "SRC-01")
            # A reviewer who quotes the note cannot see the mark.
            self.assertEqual(blocks[0]["raw_text"], "Note: Each point is an estimate.")
            self.assertEqual(pages[0]["unreadable_glyphs"], [])

    def test_renumbered_math_font_is_read_by_its_own_glyph_names(self) -> None:
        # Distiller and Ghostscript renumber embedded fonts. Read by the usual
        # position in the font, this epsilon would be reported as a Theta and
        # this sum as a large bracket.
        for font, names, expected in (
            ("HKBCNA+CMMI12", {2: "epsilon1", 3: "alpha"}, "ε"),
            ("QTPJOZ+CMEX10", {1: "summationtext"}, "∑"),
            ("QTPJOZ+CMEX10", {4: "parenleftbigg"}, MODULE.LARGE_BRACKET),
            ("QTPJOZ+CMMI12", {2: "g17"}, None),
        ):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / "font.pdf"
                make_text_pdf(pdf, [([(72, 700, "The error ~ is independent of the policy.")], "")], math_font=(font, names))
                pages, blocks, _ = MODULE.parse_bbox_layout(pdf, Path(tmp), "SRC-01")
                self.assertEqual(blocks[0]["raw_text"], "The error is independent of the policy.")
                self.assertEqual([
                    glyph["likely"] for row in pages[0]["unreadable_glyphs"] for glyph in row["glyphs"]
                ], [expected])

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
    def test_page_that_lost_most_of_its_symbols_is_read_by_ocr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "lost.pdf"
            make_text_pdf(pdf, [([(72, 700 - 30 * row, "T~e e~~ect o~ t~e ~age", 16) for row in range(4)], "")], "\x0f")
            page = self.manifest(self.ingest(pdf, root / "review", "--ocr", "auto"))["pages"][0]
            self.assertEqual(page["text_method"], "ocr")

    def test_math_font_names_the_symbol_a_control_code_draws(self) -> None:
        self.assertEqual(MODULE.likely_glyph("\x0f", "ABCDEF+CMMI10"), "ε")
        self.assertEqual(MODULE.likely_glyph("\x00", "ABCDEF+CMSY10"), "−")
        self.assertEqual(MODULE.likely_glyph("\x12", "ABCDEF+CMEX10"), MODULE.LARGE_BRACKET)
        self.assertEqual(MODULE.likely_glyph("\uf062", "ABCDEF+SymbolMT"), "β")
        self.assertEqual(MODULE.likely_glyph("\ue09e", "ABCDEF+HyhwpEQ"), "β")
        self.assertEqual(MODULE.likely_glyph("\ue017", "ABCDEF+HancomEQN"), "X")
        self.assertIsNone(MODULE.likely_glyph("\ue09e", "ABCDEF+Helvetica"))
        self.assertIsNone(MODULE.likely_glyph("\x0f", "ABCDEF+Helvetica"))
        self.assertIsNone(MODULE.likely_glyph("\x0f", None))

    def test_a_formula_from_the_hangul_word_processor_is_found_and_read(self) -> None:
        formula = "\ue016\ue0f8 \ue047 \ue09d \ue048 \ue09e\ue007\ue0f8 \ue048 \ue0f9\ue0f8"
        self.assertTrue(MODULE.equation_candidate(formula + " (2)"))
        self.assertFalse(MODULE.equation_candidate("여기서 \ue09e는 추정할 계수이고 \ue0f9는 오차항을 나타낸다"))
        glyphs = [
            {"codepoint": "", "likely": MODULE.likely_glyph(char, "HyhwpEQ")} for char in formula if char != " "
        ]
        row = {"block_id": "B1", "text": re.sub(r"[^ ]", "□", formula), "glyphs": glyphs, "ocr_text": None}
        self.assertIn("(probably 'Wt = α + βHt + ut')", MODULE.unreadable_glyph_warnings([row])[0])

    LINES = (
        "We estimate the effect of the minimum wage on employment using a panel",
        "of counties. The identifying assumption is that treated and control",
        "counties would have followed parallel trends absent the policy change.",
        "We find that a ten percent increase in the minimum wage reduces teen",
        "employment by 1.2 percent, and that the effect is concentrated in",
        "tradable industries. These results are robust to alternative control",
        "groups and to the inclusion of trends that differ by region. Our next",
        "contribution is to show that the effect is heterogeneous. Large firms",
        "do not adjust employment, whereas small firms reduce hours by half.",
    )

    def test_margin_line_numbers_stay_out_of_the_reading_surface(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "numbered.pdf"
            lines = [*self.LINES, *self.LINES[:3]]
            page = [(110, 700 - 24 * index, text) for index, text in enumerate(lines)]
            numbers = [(84, 700 - 24 * index, str(index + 1), 8) for index in range(len(lines))]
            make_text_pdf(pdf, [([*page, *numbers], "")])
            output = self.ingest(pdf, root / "review")
            manifest = self.manifest(output)
            self.assertEqual(
                [row["number"] for row in manifest["pages"][0]["margin_line_numbers"]], list(range(1, 13)),
            )
            self.assertEqual("\n".join(row["raw_text"] for row in manifest["blocks"]), "\n".join(lines))
            for block in manifest["blocks"]:
                self.assertGreaterEqual(block["bbox"][0], 109)
            self.assertTrue(any("margin line numbers" in row for row in manifest["quality"]["warnings"]))
            self.assertEqual(manifest["quality"]["status"], "ready_for_review")

    def test_every_fifth_line_number_is_recognized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "fifth.pdf"
            lines = [*self.LINES, *self.LINES, *self.LINES[:5]]
            page = [(110, 740 - 24 * index, text) for index, text in enumerate(lines)]
            numbers = [(84, 740 - 24 * index, str(index + 1), 8) for index in range(4, len(lines), 5)]
            make_text_pdf(pdf, [([*page, *numbers], "")])
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual(
                [row["number"] for row in manifest["pages"][0]["margin_line_numbers"]], [5, 10, 15, 20],
            )

    def test_first_column_of_wide_appendix_tables_is_kept(self) -> None:
        # Tables wider than their notes, on every page of an appendix.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "appendix.pdf"
            years = [
                item for index, year in enumerate(range(1990, 2002))
                for item in ((60, 660 - 16 * index, str(year)), (300, 660 - 16 * index, f"0.{41 + index}"))
            ]
            notes = [(110, 440 - 14 * index, line, 10) for index, line in enumerate(self.LINES[:5])]
            make_text_pdf(pdf, [([(110, 700, f"Table A{page}: Robustness"), *years, *notes], "") for page in (1, 2, 3)])
            output = self.ingest(pdf, root / "review")
            self.assertTrue(all(not page["margin_line_numbers"] for page in self.manifest(output)["pages"]))
            self.assertEqual((output / "manuscript.md").read_text().count("1994"), 3)

    def test_column_of_years_is_not_taken_for_line_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "years.pdf"
            text = [(110, 740 - 14 * index, line) for index, line in enumerate(self.LINES)]
            years = [
                item for index, year in enumerate(range(1990, 1999))
                for item in ((72, 560 - 14 * index, str(year)), (180, 560 - 14 * index, f"0.{41 + index}"))
            ]
            make_text_pdf(pdf, [(text, ""), (text, ""), (text, ""), ([*text, *years], "")])
            output = self.ingest(pdf, root / "review")
            self.assertTrue(all(not page["margin_line_numbers"] for page in self.manifest(output)["pages"]))
            self.assertIn("1994", (output / "manuscript.md").read_text())

    def test_detached_equation_number_is_joined_to_its_equation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "equation.pdf"
            text = [(72, 700 - 14 * index, line, 12) for index, line in enumerate(self.LINES[:3])]
            make_text_pdf(pdf, [([
                *text, (230, 620, "Y = a + b D + e"), (438, 620, "(2.1)"),
                (72, 560, "Table 1 reports the estimates of the main equation for all the counties."),
                (150, 530, "(1)"), (250, 530, "(2)"), (350, 530, "(3)"),
            ], "")])
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual(len(manifest["equations"]), 1)
            equation = manifest["equations"][0]
            self.assertEqual(equation["transcription"]["equation_number"], "(2.1)")
            self.assertEqual(equation["transcription"]["raw_unicode"], "Y = a + b D + e\n(2.1)")
            self.assertLess(equation["bbox"][0], 230)
            self.assertGreater(equation["bbox"][2], 460)

    def test_equation_number_without_an_equation_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "equation.pdf"
            text = [(72, 700 - 14 * index, line, 12) for index, line in enumerate(self.LINES[:3])]
            make_text_pdf(pdf, [([*text, (448, 620, "(7)")], "")])
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual(manifest["equations"], [])
            self.assertTrue(any("equation number(s) (7)" in row for row in manifest["pages"][0]["warnings"]))

    def test_a_table_without_rules_at_its_sides_keeps_its_first_and_last_column(self) -> None:
        def table(top: int) -> tuple[list[tuple[Any, ...]], str]:
            """A header, a panel title across the table, and two rows, with rules only between the columns."""
            cells = [
                (x, top - y, text) for y, row in (
                    (14, ("name", "(1)", "(2)", "(3)")), (54, ("wage", "0.1", "0.2", "0.3")), (74, ("size", "0.4", "0.5", "0.6")),
                ) for x, text in zip((80, 200, 320, 440), row)
            ]
            rules = [f"72 {top - y} m 520 {top - y} l" for y in (0, 20, 40, 60, 80)]
            rules += [f"{x} {top - y} m {x} {top - y - length} l" for x in (180, 300, 420) for y, length in ((0, 20), (40, 40))]
            return [*cells, (80, top - 34, "Panel A")], " ".join(rules) + " S"

        for left in (80, 50):  # The caption can start to the left of its table.
            with tempfile.TemporaryDirectory() as tmp, self.subTest(left=left):
                pdf = Path(tmp) / "open.pdf"
                (first, rules), (second, more) = table(700), table(600)
                make_text_pdf(pdf, [([*first, (left, 606, "Table 2: Firms"), *second], f"{rules} {more}")])
                candidates, warnings = MODULE.table_candidates(pdf)
                self.assertEqual(warnings, [])
                self.assertEqual([[round(x) for x in row["bbox"][::2]] for row in candidates[1]], [[72, 520]] * 2)
                for row in candidates[1]:
                    self.assertEqual(row["grid"], [
                        ["name", "(1)", "(2)", "(3)"], ["Panel A", None, None, None],
                        ["wage", "0.1", "0.2", "0.3"], ["size", "0.4", "0.5", "0.6"],
                    ])

    def test_a_page_whose_corner_is_not_at_zero_has_its_crops_in_place(self) -> None:
        rules = "\n".join([f"100 {y} m 400 {y} l S" for y in (600, 620, 640)] + [f"{x} 600 m {x} 640 l S" for x in (100, 250, 400)])
        cells = [(x, y, "0.12") for x in (110, 260) for y in (606, 626)]
        with tempfile.TemporaryDirectory() as tmp:
            boxes = []
            for corner in ((0, 0), (26, -30)):
                pdf = Path(tmp) / "page.pdf"
                make_text_pdf(pdf, [(cells, f"{rules} 100 300 200 100 re S")])
                writer = PdfWriter(clone_from=pdf)
                writer.pages[0].mediabox = RectangleObject((*corner, 612, 792))
                writer.write(pdf)
                table, graphic = (found(pdf)[0][1] for found in (MODULE.table_candidates, MODULE.page_graphic_candidates))
                boxes.append((table[0]["bbox"], next(row["bbox"] for row in graphic if row["bbox"][3] - row["bbox"][1] > 90)))
        for at_zero, moved in zip(*boxes):
            self.assertEqual([round(a - b) for a, b in zip(at_zero, moved)], [26, 0, 26, 0])

    def test_plot_grid_is_not_listed_as_a_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "grid.pdf"
            rules = "\n".join(
                [f"100 {y} m 400 {y} l S" for y in range(300, 501, 40)]
                + [f"{x} 300 m {x} 500 l S" for x in range(100, 401, 50)]
            )
            text = [(72, 700 - 14 * index, line) for index, line in enumerate(self.LINES[:3])]
            make_text_pdf(pdf, [([*text, (110, 470, "High", 9), (110, 310, "Low", 9)], rules)])
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual(manifest["tables"], [])
            self.assertTrue(any("nearly empty grid" in row for row in manifest["quality"]["warnings"]))
            # A dropped plot frame is not a limit on the review.
            self.assertEqual(manifest["quality"]["status"], "ready_for_review")

    def test_plot_below_a_table_does_not_take_its_caption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "both.pdf"
            axes = "\n".join(["150 420 m 450 420 l S", "150 520 m 450 520 l S", "150 600 m 450 600 l S",
                              "150 420 m 150 600 l S", "300 420 m 300 600 l S", "450 420 m 450 600 l S"])
            table = [(150, 740, "Table 2: Main estimates")] + [
                item for index in range(4) for item in ((150, 715 - 16 * index, f"Row {index + 1}"), (400, 715 - 16 * index, f"0.0{index + 1}"))
            ]
            make_text_pdf(pdf, [([*table, (150, 390, "Figure 2: Event study")], axes)])
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual([row["caption"] for row in manifest["tables"]], ["Table 2: Main estimates"])
            self.assertEqual(manifest["tables"][0]["status"], "bounded")
            self.assertLess(manifest["tables"][0]["bbox"][1], 60)

    def test_a_table_beside_the_grid_of_another_table_keeps_its_caption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "beside.pdf"
            rules = "\n".join(
                [f"330 {y} m 540 {y} l S" for y in (690, 670, 650)] + [f"{x} 650 m {x} 690 l S" for x in (330, 435, 540)]
            )
            items = [(60, 700, "Table 1: Sample"), (330, 700, "Table 2: Estimates")]
            items += [(x, y, text) for y in (677, 657) for x, text in ((60, "Firms"), (180, "310"), (340, "Wage"), (450, "0.12"))]
            make_text_pdf(pdf, [(items, rules)])
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual({row["caption"] for row in manifest["tables"]}, {"Table 1: Sample", "Table 2: Estimates"})

    # ``run_cli`` starts another process; these tests replace one tool of the ingestion.
    def ingest_here(self, pdf: Path, review: Path, *extra: str) -> dict[str, Any]:
        arguments = MODULE.parser().parse_args([
            "ingest", str(pdf), str(review), "--review-id", "PDF-TEST", "--source-id", "SRC-01", "--dpi", "150",
            "--semantic-backend", "none", *extra,
        ])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            MODULE.ingest(arguments)
        return self.manifest(package(review))

    CHINESE = (
        "本文利用中国地级市数字普惠金融指数与上市中小企业的匹配数据，考察数字金融",
        "对融资约束的影响。我们假定折现因子 β = 0.96，并在此基础上校准其余参数。结果",
        "表明，数字金融显著缓解了中小企业的融资约束，这一结论在一系列检验后依然稳健。",
    )

    def test_a_chinese_paper_is_read_like_an_english_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "chinese.pdf"
            page = [(110, 740 - 20 * index, text, 10) for index, text in enumerate(self.CHINESE)]
            # Poppler returns the number apart from the title, and the title in two pieces.
            page += [(110, 680, "3", 14), (140, 680, "研究", 14), (172, 680, "设计", 14)]
            page += [(110, 650, "本文的计量模型如下，其中下标分别表示企业与年份，并控制两类固定效应。", 10)]
            page += [(230, 620, "Y = α + βX + ε", 10), (440, 620, "（1）", 10)]
            page += [(210, 590, "表 1 主要变量的描述性统计", 10)]
            page += [(205, 578, "Table 1 Descriptive statistics", 9)]
            page += [
                item for row, name in enumerate(("变量", "投资", "现金流"))
                for item in ((160, 565 - 20 * row, name, 10), (300, 565 - 20 * row, f"0.1{row}", 10))
            ]
            page += [(150, 500, "注：连续变量在前后百分之一处缩尾。", 8), (210, 330, "图 1 动态效应", 10)]
            rules = [(150, 580, 450, 580), (150, 560, 450, 560), (150, 515, 450, 515),
                     (200, 350, 420, 350), (200, 350, 200, 470), (200, 370, 420, 460)]
            make_unicode_pdf(pdf, [page], rules)
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual([row["caption"] for row in manifest["tables"]], ["表 1 主要变量的描述性统计"])
            self.assertEqual([row["caption"] for row in manifest["figures"]], ["图 1 动态效应"])
            self.assertEqual([row["transcription"]["equation_number"] for row in manifest["equations"]], ["（1）"])
            self.assertEqual([row["raw_text"] for row in manifest["blocks"] if row["kind"] == "heading"], ["3 研究设计"])
            self.assertGreater(manifest["tables"][0]["bbox"][3], 290, "the note belongs to the table")
            self.assertEqual(manifest["quality"]["status"], "ready_for_review")

    def test_a_symbol_drawn_as_a_picture_is_mentioned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "pictures.pdf"
            text = [(110, 740 - 20 * index, line, 10) for index, line in enumerate(self.CHINESE)]
            missing = [(110, 600, "本文用企业的投资缺口(  )衡量投资不足的程度，并用滞后一期的数值检验。", 10)]
            meant = [(110, 600, "注：()内为聚类到企业的标准误，计算时调用了函数f()。", 10)]
            make_unicode_pdf(pdf, [text + missing, text + meant])
            pages = self.manifest(self.ingest(pdf, root / "review"))["pages"]
            self.assertTrue(any("1 pair(s) of brackets are empty" in row for row in pages[0]["warnings"]))
            self.assertFalse(any("brackets" in row for row in pages[1]["warnings"]))

    def test_line_numbers_beside_chinese_text_are_left_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "numbered.pdf"
            page = [(110, 740 - 24 * index, text, 10) for index, text in enumerate(self.CHINESE * 4)]
            make_unicode_pdf(pdf, [[*page, *((84, 740 - 24 * index, str(index + 1), 8) for index in range(12))]])
            manifest = self.manifest(self.ingest(pdf, root / "review"))
            self.assertEqual(len(manifest["pages"][0]["margin_line_numbers"]), 12)
            self.assertTrue(manifest["blocks"][0]["raw_text"].startswith("本文"))

    def test_a_manuscript_in_a_right_to_left_script_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            arabic = root / "arabic.pdf"
            lines = [(72, 700 - 20 * row, "تدرس هذه الورقة أثر الحد الأدنى للأجور") for row in range(5)]
            make_unicode_pdf(arabic, [lines], font="DejaVuSans")
            with self.assertRaisesRegex(MODULE.IngestionError, "right to left.*not supported"):
                self.ingest_here(arabic, root / "review")
            english = root / "english.pdf"
            lines = [(72, 700 - 20 * row, text) for row, text in enumerate((*self.PROSE, "الأجور means wages."))]
            make_unicode_pdf(english, [lines], font="DejaVuSans")
            manifest = self.ingest_here(english, root / "review")
            self.assertEqual(manifest["pages"][0]["text_method"], "pdf_text_layer")

    def test_text_that_poppler_has_no_font_data_for_is_reported(self) -> None:
        render = MODULE.render_pages

        def without_data(*arguments: Any, warnings: list[str], **options: Any) -> Any:
            rendered = render(*arguments, warnings=warnings, **options)
            warnings.append("pdftoppm renderer: Syntax Error: Missing language pack for 'Adobe-GB1' mapping")
            return rendered

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "synthetic.pdf"
            make_pdf(pdf)
            with mock.patch.object(MODULE, "render_pages", side_effect=without_data):
                with mock.patch.object(MODULE, "glyph_texts", return_value={1: [*"written by ", "郭", "峰"]}):
                    manifest = self.ingest_here(pdf, root / "review")
                self.assertEqual(manifest["quality"]["status"], "ready_for_review")
                self.assertTrue(any("2 character(s)" in row and "poppler-data" in row for row in manifest["pages"][0]["warnings"]))
                # OCR cannot find the characters either, because the page render lacks them.
                make_text_pdf(pdf, [([(72, 600, "2020")], "")])
                with mock.patch.object(MODULE, "glyph_texts", return_value={1: ["数"] * 900}), \
                        mock.patch.object(MODULE, "extract_ocr", side_effect=AssertionError("no OCR here")), \
                        self.assertRaisesRegex(MODULE.IngestionError, "poppler-data"):
                    self.ingest_here(pdf, root / "second")

    def test_nonsense_from_fonts_without_a_character_map_is_not_used(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "synthetic.pdf"
            text = "数字金融的发展" * 5
            make_unicode_pdf(pdf, [[(72, 700, text)]])
            with mock.patch.object(MODULE, "glyph_texts", return_value={1: [f"(cid:{ord(char)})" for char in text]}):
                manifest = self.ingest_here(pdf, root / "review", "--ocr", "never")
            self.assertEqual(manifest["pages"][0]["status"], "bounded")
            self.assertNotIn("数字", (package(root / "review") / "manuscript.md").read_text(encoding="utf-8"))
            self.assertTrue(any("do not say which characters" in row for row in manifest["pages"][0]["warnings"]))

    def test_ocr_in_the_wrong_language_is_not_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "scan.pdf"
            make_text_pdf(pdf, [([], "72 600 m 540 600 l S")])
            find = MODULE.command_path
            with mock.patch.object(MODULE, "command_path", side_effect=lambda name, *rest: find(name, *rest) or name), \
                    mock.patch.object(MODULE, "installed_ocr_languages", return_value=["eng"]), \
                    mock.patch.object(MODULE, "extract_ocr", return_value="SRO RE: BT HARA"):
                with mock.patch.object(MODULE, "unread_script", return_value="Han"):
                    manifest = self.ingest_here(pdf, root / "review")
                self.assertEqual(manifest["pages"][0]["text_method"], "none")
                self.assertTrue(any("chi_sim" in row for row in manifest["pages"][0]["warnings"]))
                # Thirteen Chinese characters are not a page without text.
                short = root / "short.pdf"
                make_unicode_pdf(short, [[(72, 700, "附录：数据说明与变量的定义")]])
                self.assertEqual(self.ingest_here(short, root / "third")["pages"][0]["text_method"], "pdf_text_layer")
                with self.assertRaisesRegex(MODULE.IngestionError, "no data for the OCR language chi_tra; install"):
                    self.ingest_here(pdf, root / "second", "--ocr-language", "eng+chi_tra")


if __name__ == "__main__":
    unittest.main()
