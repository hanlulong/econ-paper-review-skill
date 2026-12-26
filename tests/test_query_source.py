#!/usr/bin/env python3
"""Focused security, integrity, and output tests for query_source.py."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "query_source.py"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
SPEC = importlib.util.spec_from_file_location("query_source_tests", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def save_json(path: Path, value: dict) -> bytes:
    data = json.dumps(value, indent=2).encode("utf-8") + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


class QuerySourceTests(unittest.TestCase):
    def copy_fixture(self, temporary: str) -> Path:
        target = Path(temporary) / "review"
        shutil.copytree(FIXTURE, target)
        return target

    def make_pdf_review(self, temporary: str) -> Path:
        root = Path(temporary) / "review"
        evidence = root / "evidence"
        pdf_dir = evidence / "pdf-ingestion" / "SRC-01"
        source_bytes = b"%PDF-1.7\nsynthetic read-only fixture\n"
        markdown = "Alpha a.* beta.\nAlpha second occurrence.\nGamma.\n"
        page_text = "Alpha a.* beta.\nAlpha second occurrence.\n"
        render = b"synthetic-png-bytes"
        paths = {
            "source": pdf_dir / "source" / "original.pdf",
            "markdown": pdf_dir / "manuscript.md",
            "page": pdf_dir / "pages" / "page-0001.native.txt",
            "render": pdf_dir / "renders" / "page-0001.png",
        }
        for path in paths.values():
            path.parent.mkdir(parents=True, exist_ok=True)
        paths["source"].write_bytes(source_bytes)
        paths["markdown"].write_text(markdown, encoding="utf-8")
        paths["page"].write_text(page_text, encoding="utf-8")
        paths["render"].write_bytes(render)
        first = "Alpha a.* beta."
        second = "Alpha second occurrence."
        second_start = markdown.index(second)
        pipeline = "f" * 64
        ingestion = {
            "review_id": "query-pdf-001",
            "source_id": "SRC-01",
            "pipeline_fingerprint": pipeline,
            "source": {"sha256": digest(source_bytes)},
            "markdown": {
                "path": "evidence/pdf-ingestion/SRC-01/manuscript.md",
                "sha256": digest(markdown.encode()),
            },
            "pages": [{
                "page": 1,
                "text_path": "evidence/pdf-ingestion/SRC-01/pages/page-0001.native.txt",
                "text_sha256": digest(page_text.encode()),
                "render_path": "evidence/pdf-ingestion/SRC-01/renders/page-0001.png",
                "render_sha256": digest(render),
                "status": "extracted",
                "text_method": "pdf_text_layer",
            }],
            "blocks": [
                {
                    "id": "SRC-01-PDF-B0001",
                    "page": 1,
                    "bbox": [1, 2, 3, 4],
                    "kind": "paragraph",
                    "raw_text": first,
                    "markdown_start": 0,
                    "markdown_end": len(first),
                    "sha256": digest(first.encode()),
                },
                {
                    "id": "SRC-01-PDF-B0002",
                    "page": 1,
                    "bbox": [2, 3, 4, 5],
                    "kind": "paragraph",
                    "raw_text": second,
                    "markdown_start": second_start,
                    "markdown_end": second_start + len(second),
                    "sha256": digest(second.encode()),
                },
            ],
        }
        ingestion_path = pdf_dir / "ingestion.json"
        ingestion_bytes = save_json(ingestion_path, ingestion)
        anchors = [
            {
                "id": "ANC-01",
                "source_id": "SRC-01",
                "kind": "text_span",
                "start_char": 0,
                "end_char": len(first),
                "content_sha256": digest(first.encode()),
                "locator": "PDF p. 1, block SRC-01-PDF-B0001",
            },
            {
                "id": "ANC-02",
                "source_id": "SRC-01",
                "kind": "text_span",
                "start_char": second_start,
                "end_char": second_start + len(second),
                "content_sha256": digest(second.encode()),
                "locator": "PDF p. 1, block SRC-01-PDF-B0002",
            },
            {
                "id": "ANC-03",
                "source_id": "SRC-01",
                "kind": "scope",
                "start_char": 0,
                "end_char": len(markdown),
                "content_sha256": digest(markdown.encode()),
                "locator": "Complete PDF extraction",
            },
        ]
        save_json(evidence / "source-manifest.json", {
            "schema_version": "0.1",
            "review_id": "query-pdf-001",
            "sources": [{
                "id": "SRC-01",
                "role": "manuscript",
                "path": "evidence/pdf-ingestion/SRC-01/source/original.pdf",
                "media_type": "application/pdf",
                "sha256": digest(source_bytes),
                "extraction": {
                    "path": "evidence/pdf-ingestion/SRC-01/manuscript.md",
                    "sha256": digest(markdown.encode()),
                    "normalization": "none",
                    "ingestion_manifest_path": "evidence/pdf-ingestion/SRC-01/ingestion.json",
                    "ingestion_manifest_sha256": digest(ingestion_bytes),
                    "pipeline_fingerprint": pipeline,
                },
            }],
            "anchors": anchors,
        })
        save_json(evidence / "coverage.json", {
            "schema_version": "0.2",
            "review_id": "query-pdf-001",
            "units": [{
                "id": "paper",
                "source_id": "SRC-01",
                "anchor_ids": ["ANC-01", "ANC-02", "ANC-03"],
                "type": "section",
                "label": "Complete paper",
                "status": "findings",
                "finding_ids": ["FND-01"],
                "notes": "Synthetic query fixture.",
            }],
        })
        return root

    def make_text_review(self, temporary: str, files: dict[str, tuple[str, str]]) -> Path:
        """Build a review of plain text sources, given as path -> (role, text)."""
        root = Path(temporary) / "text-review"
        sources = []
        for index, (relative, (role, text)) in enumerate(files.items(), start=1):
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
            sources.append({
                "id": f"SRC-{index:02d}", "role": role, "path": relative,
                "media_type": "text/plain", "sha256": digest(text.encode("utf-8")),
                "extraction": None,
            })
        save_json(root / "evidence" / "source-manifest.json", {
            "schema_version": "0.1", "review_id": "query-text-001",
            "sources": sources, "anchors": [],
        })
        return root

    def search(self, root: Path, phrase: str, **options: object) -> dict:
        return MODULE.SourceQuery(root).query_search(
            phrase, source_ids=None, ignore_case=True,
            offset=0, limit=5, context_chars=0, **options,
        )

    def test_search_crosses_lines_blocks_and_divided_words(self) -> None:
        text = (
            "We study many firms and regions in\nthe sample period.\n\n"
            "<!-- SRC-01-PDF-B0007; page=1; bbox=1,2,3,4; method=pdf_text_layer -->\n\n"
            "We assume that treated and control counties\n\n"
            "<!-- SRC-01-PDF-B0008; page=1; bbox=1,2,3,4; method=pdf_text_layer -->\n\n4\n\n"
            "<!-- PDF page 2 -->\n\n"
            "<!-- SRC-01-PDF-B0009; page=2; bbox=1,2,3,4; method=pdf_text_layer -->\n\n"
            "would have followed parallel trends, with 1.2 per-\ncent growth, long-\nrun "
            "e\ufb00ects, clustered~standard errors, and the authors\u2019 weights.\n"
        )
        phrases = {
            "firms and regions in the sample": False,
            "treated and control counties would have followed": True,
            "1.2 percent growth": False,
            "long-run effects": False,
            "clustered standard errors": False,
            "the authors' weights": False,
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {"paper.tex": ("manuscript", text)})
            for phrase, crosses in phrases.items():
                with self.subTest(phrase=phrase):
                    payload = self.search(root, phrase)
                    self.assertEqual(len(payload["results"]), 1)
                    result = payload["results"][0]
                    start = result["context"]["match_start_char"]
                    end = result["context"]["match_end_char"]
                    # The match is the raw span, and says that it is not letter for letter.
                    self.assertEqual(result["content"], text[start:end])
                    self.assertIs(result["crosses_block"], crosses)
                    self.assertFalse(
                        result["verification"]["literal_match_in_authenticated_source"]
                    )
                    self.assertEqual(self.search(root, phrase, exact=True)["results"], [])

    def test_search_never_bridges_unrelated_text(self) -> None:
        text = "The control group.\n\nTable 3\n\nSample means differ. Region specific and 12 other trends.\n"
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {"paper.md": ("manuscript", text)})
            for phrase in (
                "control group sample means", "Table Sample", "region-specific", "and other trends",
            ):
                with self.subTest(phrase=phrase):
                    self.assertEqual(self.search(root, phrase)["results"], [])

    def test_absence_search_reads_east_asian_text_as_a_reader_does(self) -> None:
        lines = "标准误聚\n类到省份。\n\n<!-- PDF page 2 -->\n\n采用双重\n差分"
        page = (
            "本文检验平行\n\n<!-- SRC-01-PDF-B0002; page=2; kind=header_footer -->\n\n本刊经济研究\n\n"
            "<!-- SRC-01-PDF-B0003; page=2 -->\n\n趋势假设。"
        )
        cases = (
            # A sentence runs on below the running head of the next page.
            ("平行趋势", page, 1),
            # A word of two characters stands inside a sentence without spaces.
            ("聚类", "其中标准误聚类到省份层面", 1), ("雇用", "若年雇用者数", 1), ("고용", "청년 고용은 감소", 1),
            ("聚类", lines, 1), ("双重差分", lines, 1), ("省份采用", lines, 0), ("하나이다", "가운데 하나이\n다", 1),
            ("聚类", "采用DID聚类标准误", 1),
            # An abbreviation may touch a Chinese character, but no other letter.
            ("DID模型", "构建DID 模型", 1), ("DID", "构建DID模型", 1), ("SE", "BASELINE", 0), ("DiD", "DiDs模型", 0),
            ("ＳＥ", "BASELINE", 0), ("SE", "括号内为ＳＥ值", 1),
            # Typesetting adds a space beside a number, and authors differ on it.
            ("表1", "如表 1 所示", 1), ("表 1", "如表1所示", 1), ("청년 고용", "청년고용은", 1),
            ("표준오차", "강건한 표준 오차를", 1), ("구조 VAR", "구조VAR 모형", 1), ("고용", "비교하고 용이하게", 0),
            ("3215家", "包含３２１５家企业", 1), ("３２１５家", "包含3215家企业", 1), ("第(3)列", "第（3）列显示", 1), ("平行趋势", "其中标准误聚类到省份层面", 0),
            # Some PDF files store a Korean letter or a voiced kana in parts, or kana in half width.
            ("평행 추세", unicodedata.normalize("NFD", "평행 추세를 가정한다"), 1), ("データ", unicodedata.normalize("NFD", "このデータは"), 1),
            (unicodedata.normalize("NFD", "추세"), "평행 추세를", 1), ("データ", "ﾊﾟﾈﾙﾃﾞｰﾀの分析", 1), ("위약", unicodedata.normalize("NFD", "평행 추세를"), 0),
        )
        for term, text, expected in cases:
            with self.subTest(term=term, text=text), tempfile.TemporaryDirectory() as temporary:
                root = self.make_text_review(temporary, {"paper.txt": ("manuscript", text)})
                groups, _unsearched = MODULE.SourceQuery(root).absence_hits([term])
                self.assertEqual(sum(group["mentions"] for group in groups), expected)
        # The example shows the passage without the line ends of the page.
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {"paper.txt": ("manuscript", lines)})
            groups, _unsearched = MODULE.SourceQuery(root).absence_hits(["聚类", "省份"])
            self.assertEqual(groups[0]["examples"], ["标准误聚类到省份。采用双重差分"])
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {"paper.txt": ("manuscript", "The reform of the\n户口 system\nin China.")})
            groups, _unsearched = MODULE.SourceQuery(root).absence_hits(["system"])
            self.assertEqual(groups[0]["examples"], ["The reform of the 户口 system in China."])

    def test_search_returns_the_characters_of_the_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {"paper.txt": ("manuscript", "包含３２１５家企业")})
            result = self.search(root, "3215家")["results"][0]
            self.assertEqual(result["content"], "３２１５家")
            self.assertFalse(result["verification"]["literal_match_in_authenticated_source"])
            self.assertEqual(self.search(root, "3215家", exact=True)["results"], [])

    def test_a_line_end_inside_a_full_width_number_or_word_hides_nothing(self) -> None:
        marker = "\n\n<!-- SRC-01-PDF-B0012; page=2; bbox=1,2,3,4; method=pdf_text_layer -->\n\n"
        for term, text, expected in (
            ("2019年", "２０１０年から２０\n１９年まで", True), ("2019年", f"２０１０年から２０{marker}１９年まで", True),
            ("ＤＩＤモデル", f"推定はＤＩ{marker}Ｄモデル", True), ("employment", "employ-\nment", True),
            ("Granger causality", "检验方法（Ｇｒａｎｇｅｒ\nＣａｕｓａｌｉｔｙ）。", True),
            ("Granger causality", f"检验方法（Ｇｒａｎｇｅｒ{marker}Ｃａｕｓａｌｉｔｙ）。", True),
            # Two rows of a column, and two years, are not one number.
            ("1920", "年份\n２０１９\n２０２０", False), ("1920", "从２０１９\n２０２０年", False), ("2019", "２０\n１９", False),
            ("12345人", "样本共１２\n３４５人。", True), ("over time", "We measure over\u00adtime pay.", False), ("overtime", "over\u00adtime pay", True),
            # Two ordinary numbers in a column are two numbers.
            ("2019", "20\n19", False), ("2019", f"20{marker}19", False), ("GMM", "GM\nM", False),
        ):
            with self.subTest(term=term, text=text):
                searched = MODULE.searchable(text)
                self.assertEqual(len(searched), len(text))
                self.assertEqual(bool(MODULE.absence_term_pattern(term).search(searched)), expected)

    def test_absence_search_asks_for_terms_in_the_language_of_the_paper(self) -> None:
        chinese, korean = "采用双重差分法，标准误聚类到省份。", "환율이 수출에 미치는 영향을 분석한다."
        english = "\n\n{}\n\nAngrist, J. and Pischke, J. (2009). Mostly Harmless Econometrics. Princeton University Press.\n" * 3
        for text, terms, expected in (
            (chinese, ["parallel trend", "DID"], True), (korean, ["pre-trend"], True),
            (chinese, ["DID", "平行趋势"], False), (chinese, ["DID", "θ"], False), (chinese, ["ＤＩＤ"], True),
            ("We study the 户口 system in China.", ["pre-trend"], False),
            # A list of references in English does not make it an English paper.
            (chinese + english.format("参考文献", "", ""), ["clustering"], True), (korean + english.format("References", "", ""), ["clustering"], True),
            ("We study firms in China." + english.format("References", "", ""), ["clustering"], False),
        ):
            with self.subTest(text=text, terms=terms), tempfile.TemporaryDirectory() as temporary:
                # The language of another source does not count.
                root = self.make_text_review(temporary, {
                    "paper.txt": ("manuscript", text), "notes.txt": ("supplement", "Survey questions in English. " * 9),
                })
                note = MODULE.SourceQuery(root).query_absence(terms, offset=0, limit=5).get("note")
                self.assertEqual(note == MODULE.LANGUAGE_NOTE, expected)

    def test_a_decomposed_file_name_is_explained(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {unicodedata.normalize("NFD", "논문.txt"): ("manuscript", "본문")})
            with self.assertRaisesRegex(ValueError, "Name the file '논문.txt'"):
                self.search(root, "본문")

    def test_headings_without_a_space_name_the_place(self) -> None:
        text = "#标题\n\n##　一、引言\n\n## 二、数据\n\n#1 is not a heading\n"
        self.assertEqual([title for _start, title in MODULE._headings("paper.md", text)], ["标题", "一、引言", "二、数据"])

    def test_zero_hits_warn_that_absence_is_not_shown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {"paper.md": ("manuscript", "One line.\n")})
            self.assertIn("does not show that the paper leaves this out", self.search(root, "two")["note"])
            self.assertNotIn("note", self.search(root, "one"))

    def test_block_crossing_match_reports_every_overlapping_anchor(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.make_pdf_review(temporary)
            result = self.search(target, "beta. Alpha second")["results"][0]
            self.assertIsNone(result["anchor"])
            self.assertEqual(result["overlapping_anchor_ids"], ["ANC-01", "ANC-02"])

    def test_absence_search_groups_places_by_section(self) -> None:
        manuscript = (
            "# Title\n\nWe cluster by county.\n\n## Data\n\nIndustrial clusters matter. "
            "Clusters are large. These data are new.\n\n## Results\n\nNo dependence here.\n"
        )
        appendix = "\\section{Extra \\label{sec:extra}}\nSE are\nclus-\ntered.\n"
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {
                "paper.md": ("manuscript", manuscript),
                "appendix.tex": ("appendix", appendix),
                "prior.md": ("external_source", "Another paper clusters.\n"),
            })
            groups, unsearched = MODULE.SourceQuery(root).absence_hits(["cluster", "SE"])
        self.assertEqual(unsearched, [])
        self.assertEqual(
            [(group["location"], group["terms"], group["mentions"]) for group in groups],
            [
                ("SRC-01: Title", ["cluster"], 1),
                ("SRC-01: Data", ["cluster"], 2),
                # "SE" is a word of its own here, not part of "These".
                ("SRC-02: Extra", ["cluster", "SE"], 2),
            ],
        )

    def test_word_file_is_searched_in_its_extracted_text(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = self.make_text_review(temporary, {
                "paper.md": ("manuscript", "# Title\n\nNothing here.\n"),
                "appendix.docx": ("appendix", "binary stand-in"),
            })
            extracted = "# Extra tables\n\nWe cluster by county.\n".encode("utf-8")
            (root / "appendix.docx").write_bytes(b"PK\x03\x04\xff\xfe")
            (root / "appendix.md").write_bytes(extracted)
            manifest_path = root / "evidence" / "source-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["sources"][1].update({
                "media_type": (
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                ),
                "sha256": digest((root / "appendix.docx").read_bytes()),
                "extraction": {
                    "path": "appendix.md", "sha256": digest(extracted), "normalization": "none",
                },
            })
            save_json(manifest_path, manifest)
            groups, unsearched = MODULE.SourceQuery(root).absence_hits(["cluster", "survey"])
            self.assertEqual(unsearched, [])
            self.assertEqual([group["location"] for group in groups], ["SRC-02: Extra tables"])

            (root / "appendix.md").write_bytes(extracted + b"changed")
            with self.assertRaisesRegex(ValueError, "SRC-02 extraction SHA-256"):
                MODULE.SourceQuery(root).absence_hits(["cluster", "survey"])

    def test_absence_search_reads_the_page_text_that_extraction_lost(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.make_pdf_review(temporary)
            pdf_dir = target / "evidence" / "pdf-ingestion" / "SRC-01"
            page = pdf_dir / "pages" / "page-0001.native.txt"
            page.write_bytes(page.read_bytes() + b"Note: robust standard errors.\n")
            ingestion_path = pdf_dir / "ingestion.json"
            ingestion = json.loads(ingestion_path.read_text(encoding="utf-8"))
            ingestion["pages"][0]["text_sha256"] = digest(page.read_bytes())
            manifest_path = target / "evidence" / "source-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["sources"][0]["extraction"]["ingestion_manifest_sha256"] = digest(
                save_json(ingestion_path, ingestion)
            )
            save_json(manifest_path, manifest)
            self.assertEqual(self.search(target, "robust standard errors")["results"], [])
            groups, _unsearched = MODULE.SourceQuery(target).absence_hits(["standard error", "gamma"])
            self.assertEqual([group["location"] for group in groups], ["SRC-01 p. 1"])
            self.assertEqual(groups[0]["terms"], ["gamma", "standard error"])

    @staticmethod
    def tree_hashes(root: Path) -> dict[str, str]:
        return {
            path.relative_to(root).as_posix(): digest(path.read_bytes())
            for path in root.rglob("*") if path.is_file()
        }

    def test_exact_anchor_is_authenticated_and_query_is_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            before = self.tree_hashes(target)
            payload = MODULE.SourceQuery(target).query_anchors(
                ["ANC-01"], context_chars=20, max_content_chars=1_000
            )
            self.assertEqual(before, self.tree_hashes(target))
            result = payload["results"][0]
            self.assertEqual(
                result["content"],
                "The equilibrium action is unique for every parameter value.",
            )
            self.assertTrue(result["verification"]["source_file_sha256"])
            self.assertTrue(result["verification"]["exact_span_sha256"])
            self.assertTrue(result["context"]["navigation_only"])

    def test_pdf_anchor_locator_is_derived_from_authenticated_block(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.make_pdf_review(temporary)
            manifest_path = target / "evidence" / "source-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["anchors"][0]["locator"] = "PDF p. 999, block FABRICATED"
            save_json(manifest_path, manifest)
            result = MODULE.SourceQuery(target).query_anchors(
                ["ANC-01"], context_chars=0, max_content_chars=1_000
            )["results"][0]
            self.assertIn("PDF p. 1", result["locator"])
            self.assertIn("SRC-01-PDF-B0001", result["locator"])
            self.assertNotIn("999", result["locator"])
            self.assertTrue(
                result["verification"]["pdf_locator_from_authenticated_block"]
            )

    def test_coverage_lists_units_and_paginates_authenticated_anchors(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.make_pdf_review(temporary)
            query = MODULE.SourceQuery(target)
            listing = query.query_coverage(
                None, offset=0, limit=1, context_chars=0, max_content_chars=1_000
            )
            self.assertEqual(listing["results"][0]["id"], "paper")
            payload = query.query_coverage(
                "paper", offset=1, limit=1, context_chars=10, max_content_chars=1_000
            )
            self.assertEqual(payload["results"][0]["anchor"]["id"], "ANC-02")
            self.assertEqual(payload["pagination"]["next_offset"], 2)
            self.assertTrue(payload["results"][0]["verification"]["extraction_sha256"])

    def test_pdf_page_returns_verified_locator_render_and_exact_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.make_pdf_review(temporary)
            payload = MODULE.SourceQuery(target).query_page(
                "SRC-01", 1, offset=0, limit=1, max_content_chars=1_000
            )
            self.assertEqual(payload["page"]["locator"], "PDF p. 1")
            self.assertTrue(payload["page"]["verification"]["page_render_sha256"])
            result = payload["results"][0]
            self.assertEqual(result["content"], "Alpha a.* beta.")
            self.assertEqual(result["anchor"]["id"], "ANC-01")
            self.assertTrue(result["verification"]["exact_span_sha256"])

    def test_pdf_page_rejects_tampered_text_or_render(self) -> None:
        paths = (
            "evidence/pdf-ingestion/SRC-01/pages/page-0001.native.txt",
            "evidence/pdf-ingestion/SRC-01/renders/page-0001.png",
        )
        for relative in paths:
            with self.subTest(path=relative), tempfile.TemporaryDirectory() as temporary:
                target = self.make_pdf_review(temporary)
                path = target / relative
                path.write_bytes(path.read_bytes() + b"tamper")
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    MODULE.SourceQuery(target).query_page(
                        "SRC-01", 1, offset=0, limit=1, max_content_chars=1_000
                    )

    def test_literal_search_escapes_regex_and_is_navigation_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.make_pdf_review(temporary)
            payload = MODULE.SourceQuery(target).query_search(
                "a.*", source_ids=["SRC-01"], ignore_case=False,
                offset=0, limit=5, context_chars=12,
            )
            self.assertTrue(payload["navigation_only"])
            self.assertEqual(len(payload["results"]), 1)
            result = payload["results"][0]
            self.assertEqual(result["content"], "a.*")
            self.assertTrue(result["context"]["navigation_only"])
            self.assertTrue(result["verification"]["literal_match_in_authenticated_source"])

    def test_tampering_in_each_authentication_layer_is_rejected(self) -> None:
        cases = (
            ("extraction", "evidence/pdf-ingestion/SRC-01/manuscript.md"),
            ("source", "evidence/pdf-ingestion/SRC-01/source/original.pdf"),
            ("ingestion", "evidence/pdf-ingestion/SRC-01/ingestion.json"),
        )
        for label, relative in cases:
            with self.subTest(layer=label), tempfile.TemporaryDirectory() as temporary:
                target = self.make_pdf_review(temporary)
                path = target / relative
                path.write_bytes(path.read_bytes() + b"tamper")
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    MODULE.SourceQuery(target).query_anchors(
                        ["ANC-01"], context_chars=0, max_content_chars=1_000
                    )

    def test_unsafe_source_paths_fail_closed_on_all_platforms(self) -> None:
        unsafe_paths = (
            "../outside.md",
            "/tmp/outside.md",
            "C:\\Temp\\paper.md",
            "evidence/bad?.md",
            "evidence/bad*.md",
            "evidence/bad<name>.md",
            "evidence/bad|name.md",
            'evidence/bad"name.md',
            "evidence/COM¹.txt",
            "evidence/LPT³.json",
        )
        for unsafe in unsafe_paths:
            with self.subTest(path=unsafe), tempfile.TemporaryDirectory() as temporary:
                target = self.copy_fixture(temporary)
                manifest_path = target / "evidence" / "source-manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["sources"][0]["path"] = unsafe
                save_json(manifest_path, manifest)
                with self.assertRaisesRegex(ValueError, "unsafe.*path"):
                    MODULE.SourceQuery(target).query_anchors(
                        ["ANC-01"], context_chars=0, max_content_chars=1_000
                    )

    def test_coverage_unit_cannot_borrow_another_sources_anchor(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            manifest_path = target / "evidence" / "source-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            second = {**manifest["sources"][0], "id": "SRC-02"}
            manifest["sources"].append(second)
            save_json(manifest_path, manifest)
            coverage_path = target / "evidence" / "coverage.json"
            coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
            coverage["units"][0]["source_id"] = "SRC-02"
            save_json(coverage_path, coverage)
            with self.assertRaisesRegex(ValueError, "borrows anchor"):
                MODULE.SourceQuery(target).query_coverage(
                    None, offset=0, limit=1,
                    context_chars=0, max_content_chars=1_000,
                )

    def test_pdf_artifact_paths_cannot_cross_source_roots(self) -> None:
        cases = ("source", "extraction", "ingestion", "page_text", "page_render")
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                target = self.make_pdf_review(temporary)
                evidence = target / "evidence"
                source_two = evidence / "pdf-ingestion" / "SRC-02"
                manifest_path = evidence / "source-manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                source = manifest["sources"][0]
                ingestion_path = evidence / "pdf-ingestion" / "SRC-01" / "ingestion.json"
                ingestion = json.loads(ingestion_path.read_text(encoding="utf-8"))

                if case == "source":
                    destination = source_two / "source" / "original.pdf"
                    destination.parent.mkdir(parents=True)
                    destination.write_bytes((target / source["path"]).read_bytes())
                    source["path"] = "evidence/pdf-ingestion/SRC-02/source/original.pdf"
                elif case == "extraction":
                    destination = source_two / "manuscript.md"
                    destination.parent.mkdir(parents=True)
                    data = (target / source["extraction"]["path"]).read_bytes()
                    destination.write_bytes(data)
                    borrowed = "evidence/pdf-ingestion/SRC-02/manuscript.md"
                    source["extraction"]["path"] = borrowed
                    source["extraction"]["sha256"] = digest(data)
                    ingestion["markdown"]["path"] = borrowed
                    ingestion["markdown"]["sha256"] = digest(data)
                    ingestion_bytes = save_json(ingestion_path, ingestion)
                    source["extraction"]["ingestion_manifest_sha256"] = digest(ingestion_bytes)
                elif case == "ingestion":
                    destination = source_two / "ingestion.json"
                    destination.parent.mkdir(parents=True)
                    data = ingestion_path.read_bytes()
                    destination.write_bytes(data)
                    source["extraction"]["ingestion_manifest_path"] = (
                        "evidence/pdf-ingestion/SRC-02/ingestion.json"
                    )
                    source["extraction"]["ingestion_manifest_sha256"] = digest(data)
                else:
                    field = "text_path" if case == "page_text" else "render_path"
                    hash_field = "text_sha256" if case == "page_text" else "render_sha256"
                    original = target / ingestion["pages"][0][field]
                    destination = source_two / original.name
                    destination.parent.mkdir(parents=True)
                    data = original.read_bytes()
                    destination.write_bytes(data)
                    ingestion["pages"][0][field] = (
                        f"evidence/pdf-ingestion/SRC-02/{original.name}"
                    )
                    ingestion["pages"][0][hash_field] = digest(data)
                    ingestion_bytes = save_json(ingestion_path, ingestion)
                    source["extraction"]["ingestion_manifest_sha256"] = digest(ingestion_bytes)
                save_json(manifest_path, manifest)

                query = MODULE.SourceQuery(target)
                with self.assertRaisesRegex(ValueError, "canonical ingestion root"):
                    if case in {"page_text", "page_render"}:
                        query.query_page(
                            "SRC-01", 1, offset=0, limit=1, max_content_chars=1_000
                        )
                    else:
                        query.query_anchors(
                            ["ANC-01"], context_chars=0, max_content_chars=1_000
                        )

    def test_output_cap_returns_valid_bounded_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.make_pdf_review(temporary)
            payload = MODULE.SourceQuery(target).query_search(
                "a", source_ids=["SRC-01"], ignore_case=True,
                offset=0, limit=50, context_chars=2_000,
            )
            output = MODULE.bounded_json(payload, 2_048)
            self.assertLessEqual(len(output), 2_048)
            parsed = json.loads(output)
            self.assertTrue(parsed["navigation_only"])
            self.assertTrue(all(
                row["context"]["navigation_only"] for row in parsed["results"]
            ))
            self.assertTrue(all(
                "match_start_char" in row["context"]
                and "match_end_char" in row["context"]
                for row in parsed["results"]
            ))

    def test_output_cap_never_silently_drops_requested_anchor_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            payload = MODULE.SourceQuery(target).query_anchors(
                ["ANC-01", "ANC-02", "ANC-03", "ANC-100", "ANC-101"],
                context_chars=2_000,
                max_content_chars=32_000,
            )
            with self.assertRaisesRegex(ValueError, "narrow the query"):
                MODULE.bounded_json(payload, 2_048)

    def test_cli_emits_compact_json_and_rejects_invalid_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(target), "anchor", "ANC-01"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("\n  ", result.stdout)
            absence = subprocess.run(
                [sys.executable, str(SCRIPT), str(target), "absence", "equilibrium", "unique"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(absence.returncode, 0, absence.stderr)
            self.assertIn("equilibrium", json.loads(absence.stdout)["results"][0]["terms"])
            self.assertEqual(json.loads(result.stdout)["command"], "anchor")
            rejected = subprocess.run(
                [
                    sys.executable, str(SCRIPT), str(target), "anchor", "ANC-01",
                    "--max-output-bytes", "1000000",
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("max_output_bytes", rejected.stderr)


if __name__ == "__main__":
    unittest.main()
