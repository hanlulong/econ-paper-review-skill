#!/usr/bin/env python3
"""A full review whose manuscript is a double-spaced, line-numbered PDF."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "econ-review" / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))

import propose_source_inventory  # noqa: E402
import source_text  # noqa: E402
import validate_review  # noqa: E402
from test_pdf_ingestion import compatible_pdf_runtime, make_text_pdf  # noqa: E402


LOCATORS = {
    "ANC-01": "PDF p. 1, Section 3, paragraph 1",
    "ANC-02": "PDF p. 1, Section 3, paragraph 2",
    "ANC-100": "PDF p. 1, title",
    "ANC-101": "PDF p. 1, Section 1",
    "ANC-102": "PDF p. 1, Section 2",
    "ANC-103": "PDF p. 1, Section 3",
}
BETWEEN_WORDS = r"(?:\s*<!--[^<>]*-->\s*(?:## )?|\s+)+"


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def print_paper(paper: str, path: Path) -> None:
    """Set the fixture paper as a manuscript under submission: narrow, spaced and numbered."""
    items: list[tuple[Any, ...]] = []
    height = 740
    paragraphs = [re.sub(r"^#+ ", "", part) for part in paper.strip().split("\n\n")]
    for paragraph in [*paragraphs, "A second parameter ~ plays no role."]:
        line = ""
        for word in [*paragraph.split(), None]:
            if word is not None and len(line) + len(word) < 44:
                line = f"{line} {word}".strip()
                continue
            items.append((110, height, line))
            line = word or ""
            height -= 24
        height -= 10
    numbers = [(84, item[1], str(index), 8) for index, item in enumerate(items, 1)]
    make_text_pdf(path, [([*items, *numbers], "")], symbol="β")


def build_review(root: Path) -> Path:
    """The valid fixture review, with its Markdown manuscript replaced by an ingested PDF."""
    review = root / "review"
    shutil.copytree(FIXTURE, review)
    evidence = review / "evidence"
    paper = (review / "synthetic-paper.md").read_text(encoding="utf-8")
    old_anchors = load(evidence / "source-manifest.json")["anchors"]
    print_paper(paper, root / "paper.pdf")
    subprocess.run(
        [
            sys.executable, str(SCRIPTS / "pdf_ingestion.py"), "ingest", str(root / "paper.pdf"), str(review),
            "--review-id", "synthetic-valid-001", "--source-id", "SRC-01", "--ocr", "never", "--dpi", "150",
            "--semantic-backend", "none",
        ],
        check=True, capture_output=True,
    )
    package = evidence / "pdf-ingestion" / "SRC-01"
    markdown = (package / "manuscript.md").read_text(encoding="utf-8")
    manifest = load(package / "source-manifest.generated.json")
    scope_id = next(row["id"] for row in manifest["anchors"] if row["kind"] == "scope")
    replacements = {'"ANC-03"': f'"{scope_id}"', "synthetic-paper.md": manifest["sources"][0]["path"]}
    for anchor in old_anchors:
        if anchor["kind"] == "scope":
            continue
        words = [word for word in paper[anchor["start_char"]:anchor["end_char"]].split() if word.strip("#")]
        found = re.search(BETWEEN_WORDS.join(map(re.escape, words)), markdown)
        assert found, anchor["id"]
        same_span = [
            row["id"] for row in manifest["anchors"]
            if (row["start_char"], row["end_char"]) == found.span()
        ]
        manifest["anchors"] = [row for row in manifest["anchors"] if row["id"] not in same_span]
        manifest["anchors"].append({
            "id": anchor["id"], "source_id": "SRC-01", "kind": "text_span",
            "start_char": found.start(), "end_char": found.end(),
            "content_sha256": hashlib.sha256(found.group(0).encode("utf-8")).hexdigest(),
            "locator": LOCATORS[anchor["id"]],
        })
        for field in ("locator", "first_use"):
            replacements[f'"{field}": "{anchor["locator"]}"'] = f'"{field}": "{LOCATORS[anchor["id"]]}"'
    save(evidence / "source-manifest.json", manifest)
    for name in (
        "evidence/analytical-audit.json", "evidence/candidates.json", "evidence/claims.json",
        "evidence/coverage.json", "evidence/writing.json", "findings.json", "run.json",
    ):
        text = (review / name).read_text(encoding="utf-8")
        for before, after in replacements.items():
            text = text.replace(before, after)
        (review / name).write_text(text, encoding="utf-8")
    run = load(review / "run.json")
    run["assessment_boundary"]["sources"][0]["sha256"] = manifest["sources"][0]["sha256"]
    save(review / "run.json", run)

    coverage = load(evidence / "coverage.json")
    coverage["source_inventory"] = []
    save(evidence / "coverage.json", coverage)
    proposal = propose_source_inventory.propose(review, "SRC-01", "paper")
    manifest["anchors"].extend(proposal["anchors_to_add"])
    save(evidence / "source-manifest.json", manifest)
    coverage["source_inventory"] = proposal["source_inventory_rows_to_add"]
    coverage["units"][0]["anchor_ids"] = [row["id"] for row in manifest["anchors"]]
    save(evidence / "coverage.json", coverage)

    claims = load(evidence / "claims.json")
    inventory = claims["terminology_inventory"]
    block = next(row for row in load(package / "ingestion.json")["blocks"] if "β" in row["raw_text"])
    anchor_id = next(row["id"] for row in manifest["anchors"] if row["start_char"] == block["markdown_start"])
    inventory["candidates"].append({
        "id": "TRM-CAND-05", "source_id": "SRC-01", "candidate": "β", "codepoints": ["U+03B2"],
        "occurrence_anchor_ids": [anchor_id], "disposition": "non_load_bearing", "term_id": None,
        "first_use_anchor_id": anchor_id, "definition_anchor_ids": [], "definition_absence_anchor_ids": [],
        "reason": "The paper names this parameter once and says that it plays no role.",
    })
    inventory["sources"][0]["method"] = "pdf_ingestion"
    inventory["sources"][0]["candidate_ids"].append("TRM-CAND-05")
    save(evidence / "claims.json", claims)
    (review / "synthetic-paper.md").unlink()
    (review / "finalization.json").unlink()
    refresh_reports(review)
    return review


def refresh_reports(review: Path) -> None:
    for script in ("generate_coverage.py", "generate_reports.py"):
        subprocess.run([sys.executable, str(SCRIPTS / script), str(review)], check=True, capture_output=True)


def review_errors(review: Path) -> list[str]:
    return [row for row in validate_review.validate_review(review) if "finalization.json" not in row]


@unittest.skipUnless(compatible_pdf_runtime(), "Poppler and the core PDF packages are required")
class PdfSourceReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.workspace.cleanup)
        cls.base = build_review(Path(cls.workspace.name))

    def review(self) -> Path:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        target = Path(workspace.name) / "review"
        shutil.copytree(self.base, target)
        return target

    def test_full_review_of_a_line_numbered_pdf_is_valid(self) -> None:
        # Its quotations run over several blocks, its terminology map holds an
        # economic term, and its locators name sections the block anchors do not.
        self.assertEqual(review_errors(self.base), [])
        manifest = load(self.base / "evidence" / "source-manifest.json")
        markdown = (self.base / manifest["sources"][0]["extraction"]["path"]).read_text(encoding="utf-8")
        anchor = next(row for row in manifest["anchors"] if row["id"] == "ANC-01")
        self.assertIn("<!--", markdown[anchor["start_char"]:anchor["end_char"]])

    def test_report_prints_the_sentence_without_markers(self) -> None:
        report = (self.base / "report.md").read_text(encoding="utf-8")
        self.assertIn("The equilibrium action is unique for every parameter value.", report)
        self.assertNotIn("SRC-01-PDF-B", report)

    def test_markers_copied_into_a_quotation_are_accepted_and_never_printed(self) -> None:
        review = self.review()
        manifest = load(review / "evidence" / "source-manifest.json")
        markdown = (review / manifest["sources"][0]["extraction"]["path"]).read_text(encoding="utf-8")
        anchor = next(row for row in manifest["anchors"] if row["id"] == "ANC-01")
        findings = load(review / "findings.json")
        row = next(
            row for finding in findings["findings"] for row in finding["evidence"] if row["anchor_id"] == "ANC-01"
        )
        row["content"] = markdown[anchor["start_char"]:anchor["end_char"]]
        self.assertIn("<!--", row["content"])
        save(review / "findings.json", findings)
        refresh_reports(review)
        self.assertEqual(review_errors(review), [])
        self.assertNotIn("SRC-01-PDF-B", (review / "report.md").read_text(encoding="utf-8"))

    def test_a_changed_word_in_a_quotation_across_blocks_is_an_error(self) -> None:
        review = self.review()
        findings = load(review / "findings.json")
        row = next(
            row for finding in findings["findings"] for row in finding["evidence"] if row["anchor_id"] == "ANC-01"
        )
        row["content"] = row["content"].replace("every", "each")
        save(review / "findings.json", findings)
        self.assertTrue(any("not verbatim" in error for error in review_errors(review)))

    def test_symbol_without_a_row_is_named(self) -> None:
        review = self.review()
        claims = load(review / "evidence" / "claims.json")
        inventory = claims["terminology_inventory"]
        inventory["candidates"].pop()
        inventory["sources"][0]["candidate_ids"].remove("TRM-CAND-05")
        save(review / "evidence" / "claims.json", claims)
        errors = [error for error in review_errors(review) if "terminology source" in error]
        self.assertEqual(errors, [
            "PDF terminology source SRC-01 has no candidate row for 1 symbol(s) of the ingestion: β",
        ])

    def test_location_that_contradicts_its_anchor_names_both(self) -> None:
        review = self.review()
        findings = load(review / "findings.json")
        row = next(
            row for finding in findings["findings"] for row in finding["evidence"] if row["anchor_id"] == "ANC-01"
        )
        row["locator"]["section"] = "4"
        save(review / "findings.json", findings)
        errors = [error for error in review_errors(review) if "does not reconcile to anchor ANC-01" in error]
        self.assertTrue(errors)
        self.assertIn("section '4'", errors[0])
        self.assertIn("'PDF p. 1, Section 3, paragraph 1'", errors[0])


class PdfSourceTextTests(unittest.TestCase):
    PASSAGE = (
        "We find that the effect is\n\n"
        "<!-- SRC-01-PDF-B0007; page=3; bbox=300,740,306,750; method=pdf_text_layer; kind=header_footer -->\n\n3\n\n"
        "<!-- PDF page 4 -->\n\n"
        "<!-- SRC-01-PDF-B0008; page=4; bbox=72,72,300,84; method=pdf_text_layer -->\n\n"
        "concentrated in small firms."
    )

    def test_sentence_continues_across_a_page_break(self) -> None:
        sentence = "We find that the effect is concentrated in small firms."
        self.assertTrue(source_text.matches_source_text(sentence, self.PASSAGE))
        self.assertEqual(" ".join(source_text.drop_pdf_markers(self.PASSAGE).split()), sentence)

    def test_text_between_the_two_halves_must_be_quoted(self) -> None:
        passage = self.PASSAGE.replace("; kind=header_footer", "").replace("\n\n3\n\n", "\n\n1 See Table A2.\n\n")
        self.assertFalse(source_text.matches_source_text(
            "We find that the effect is concentrated in small firms.", passage,
        ))

    def test_passage_inside_one_block_must_match_exactly(self) -> None:
        self.assertTrue(source_text.matches_source_text("small firms\nadjust", "small firms\nadjust"))
        self.assertFalse(source_text.matches_source_text("small firms adjust", "small firms\nadjust"))


    def test_a_word_split_at_the_end_of_a_line_is_one_word(self) -> None:
        marker = "<!-- SRC-01-PDF-B0008; page=4; bbox=72,72,300,84; method=pdf_text_layer -->"
        passage = f"parallel em-\n\n{marker}\n\nployment in labor-\n\n{marker}\n\nmarket data, 1990–\n\n{marker}\n\n1995"
        for quoted, expected in (
            ("parallel employment in labor-market data, 1990–1995", True),
            ("parallel em-\nployment in labor-\nmarket data, 1990–\n1995", True),
            ("parallel unemployment in labor-market data, 1990–1995", False),
            ("parallel employment in labor-market data, 19901995", False),
            ("parallel employment in the labor-market data, 1990–1995", False),
        ):
            with self.subTest(quoted=quoted):
                self.assertEqual(source_text.matches_source_text(quoted, passage), expected)
        # Inside one block, a transcription may do the same; a verbatim quotation may not.
        block = "parallel em-\nployment trends"
        self.assertFalse(source_text.matches_source_text("parallel employment trends", block))
        for content in ("parallel employment trends", "[Rendered transcription] parallel employment trends"):
            self.assertTrue(validate_review.same_transcription(content, block))

    def test_a_term_is_found_where_a_reader_finds_it(self) -> None:
        passage = "Labor produc-\ntivity rises when workers did move. We set β = 2."
        for term, expected in (
            ("labor productivity", True), ("Labor productivity", True), ("β", True),
            ("DiD", False), ("Β", False), ("labor supply", False), ("", False),
        ):
            with self.subTest(term=term):
                self.assertEqual(validate_review.term_occurs(term, passage), expected)


def printed(*lines: str) -> str:
    """Lines of a spaced manuscript as PDF ingestion writes them, one block each."""
    marker = "<!-- SRC-01-PDF-B{:04d}; page=1; bbox=72,72,300,84; method=pdf_text_layer -->"
    return "\n\n".join(f"{marker.format(number)}\n\n{line}" for number, line in enumerate(lines, start=1))


class EastAsianSourceTextTests(unittest.TestCase):
    CHINESE = printed("研究发现，数字金融", "发展显著促进创新。企业", "专利数量增加约 12.5%，标准误聚", "类到省份。采用 GMM", "estimator 估计")
    JAPANESE = printed("標本は４７都道府県、２０１０年から２０", "１９年までであり、クラスタ", "ーを用いた。")
    KOREAN = printed("고용은 가장 중요한 쟁점 가운데 하나이", "다. 그러나 선행", "연구들의 견해는 GDP", "와 다르다.")

    def check(self, passage: str, cases: tuple[tuple[str, bool], ...]) -> None:
        for quoted, expected in cases:
            with self.subTest(quoted=quoted):
                self.assertEqual(source_text.matches_source_text(quoted, passage), expected)
                self.assertEqual(validate_review.same_transcription(quoted, passage), expected)

    def test_a_chinese_line_end_is_nothing(self) -> None:
        full = "研究发现，数字金融发展显著促进创新。企业专利数量增加约 12.5%，标准误聚类到省份。采用 GMM estimator 估计"
        self.check(self.CHINESE, (
            (full, True),
            (source_text.drop_pdf_markers(self.CHINESE), True),
            (full.replace("显著", "不显著"), False),
            (full.replace("数字金融", "数字经济"), False),
            (full.replace("12.5", "125"), False),
            (full.replace("GMM estimator", "GMMestimator"), False),
        ))
        self.check(printed("基于2011", "—2020年数据"), (("基于2011—2020年数据", True), ("基于20112020年数据", False)))
        # A hyphen at the end of a line divides no Chinese word.
        self.check(printed("比较供给-", "需求"), (("比较供给-需求", True), ("比较供给需求", False)))
        # Some PDFs store a radical in place of the character that looks the same.
        self.check(printed("企业的⼯", "业产值"), (("企业的工业产值", True), ("企业的土业产值", False)))
        self.check(printed("企业的工", "业产值"), (("企业的⼯业产值", True),))
        # Many journals store digits and Latin letters with the width of a Chinese character.
        self.check(printed("增加约１２．５％，", "ＧＤＰ上升"), (("增加约12.5%，GDP上升", True), ("增加约12.6%，GDP上升", False)))

    def test_a_japanese_line_end_is_nothing(self) -> None:
        full = "標本は４７都道府県、２０１０年から２０１９年までであり、クラスターを用いた。"
        self.check(self.JAPANESE, ((full, True), (full.replace("９年", "８年"), False), (full.replace("ター", "タ"), False)))

    def test_a_korean_word_may_be_divided_only_at_a_line_end(self) -> None:
        full = "고용은 가장 중요한 쟁점 가운데 하나이다. 그러나 선행 연구들의 견해는 GDP와 다르다."
        self.check(self.KOREAN, (
            (full, True),
            (full.replace("선행 연구", "선행연구"), True),
            (full.replace("가장 중요한", "가장중요한"), False),
            (full.replace("고용은", "고 용은"), False),
            (full.replace("중요한", "주요한"), False),
        ))
        self.check(printed("가계부채(DSR 기준", ")가 소비에"), (("가계부채(DSR 기준)가 소비에", True),))
        # Some PDF files store each letter in parts.
        in_parts = unicodedata.normalize("NFD", printed("고용은 늘", "었다"))
        self.check(in_parts, (("고용은 늘었다", True), ("고용은 줄었다", False)))
        self.check(printed("고용은 감소하였다.", "그러나 연구개발", "(R&D)은 늘었다."), (
            ("고용은 감소하였다. 그러나 연구개발(R&D)은 늘었다.", True), ("고용은 감소하였다.그러나 연구개발(R&D)은 늘었다.", False),
        ))

    def test_a_quotation_inside_one_block_is_still_exact(self) -> None:
        self.assertFalse(source_text.matches_source_text("约12.5%", "约 12.5%"))
        self.assertFalse(source_text.matches_source_text("研究发现,创新", "研究发现，创新"))

    def test_two_full_width_numbers_are_not_one(self) -> None:
        self.assertFalse(validate_review.same_transcription("观测值 123456", "观测值 １２３ ４５６"))
        self.assertTrue(validate_review.same_transcription("观测值 123 456", "观测值 １２３ ４５６"))
        self.assertTrue(validate_review.same_transcription("自2019年起", "自２０\n１９年起"))

    def test_half_width_kana_are_the_same_words(self) -> None:
        self.assertTrue(validate_review.same_transcription("データを使う", "ﾃﾞｰﾀを使う"))
        self.assertTrue(validate_review.term_occurs("パネル", "ﾊﾟﾈﾙ分析"))
        self.assertFalse(validate_review.same_transcription("テータ", "ﾃﾞｰﾀ"))

    def test_a_wide_comma_at_a_line_end_is_followed_by_nothing(self) -> None:
        passage, reading = "企业增长，\nGDP上升", "企业增长，GDP上升"
        self.assertEqual(validate_review.normalize_quote(passage), validate_review.normalize_quote(reading))
        self.assertTrue(validate_review.same_transcription(reading, passage))

    def test_two_codes_of_one_angle_bracket_are_equal(self) -> None:
        # Some English PDFs store "〈x, y〉" with U+2329, which Unicode replaces by U+3008.
        stored, typed = "the norm \u2329x, y\u232a is", "the norm \u3008x, y\u3009 is"
        self.assertEqual(validate_review.normalize_quote(stored), validate_review.normalize_quote(typed))
        self.assertTrue(validate_review.same_transcription(typed, stored))

    def test_a_term_is_found_across_a_line_end(self) -> None:
        for term, passage, expected in (
            ("企业专利数量", self.CHINESE, True), ("聚类", self.CHINESE, True), ("平行趋势", self.CHINESE, False),
            ("クラスター", self.JAPANESE, True), ("하나이다", self.KOREAN, True), ("GMMestimator", self.CHINESE, False),
            ("Treat", "变量Ｔｒｅａｔ为", True),
        ):
            with self.subTest(term=term):
                self.assertEqual(validate_review.term_occurs(term, passage), expected)


class LocatorAgreementTests(unittest.TestCase):
    INGESTED = "PDF p. 7, bbox 110.854,125.806,120.538,141.093, block SRC-01-PDF-B0004"

    def conflict(self, field: str, value: Any, locator: str) -> bool:
        return validate_review.locator_field_conflicts(field, value, locator)

    def test_a_page_anchor_accepts_any_section_but_not_another_page(self) -> None:
        for field, value in (("section", "3"), ("section", "Abstract"), ("paragraph", "2"), ("equation", "7"), ("page", 7)):
            self.assertFalse(self.conflict(field, value, self.INGESTED), (field, value))
        self.assertTrue(self.conflict("page", 8, self.INGESTED))

    def test_the_same_place_written_differently_agrees(self) -> None:
        for field, value, locator in (
            ("section", "Section 3", "Section 3, paragraph 1"),
            ("section", "3", "Section 3.2, paragraph 1"),
            ("section", "Abstract", "Abstract, paragraph 1"),
            ("section", "Appendix A.2", "Appendix A.2, paragraph 1"),
            ("section", "4.1 Identification", "PDF p. 12, Section 4.1, paragraph 2"),
            ("section", "Results", "Section 5, paragraph 2"),
            ("equation", "7", "Section 4.2, Equation (7)"),
            ("equation", "(A.2)", "Appendix A, Eq. A.2"),
            ("page", 5, "PDF pp. 5-6, Section 2"),
            ("section", "3", "PDF pp. 9-10, Sections 2 and 3"),
            ("section", "5", "Sections 4–6"),
            ("section", "3", "Appendix A, Section 3, paragraph 1"),
            ("section", "Appendix A2", "Appendix A.2, paragraph 1"),
            ("section", "3", "Section III, paragraph 1"),
            ("section", "Results", "PDF p. 12, cross-section regressions, row 3"),
            ("section", "Introduction", "PDF p. 3, section heading"),
            ("equation", "3", "Equation (3a)"),
        ):
            self.assertFalse(self.conflict(field, value, locator), (field, value, locator))

    def test_a_different_place_conflicts(self) -> None:
        for field, value, locator in (
            ("section", "4", "Section 3.2, paragraph 1"),
            ("section", "3.2", "Section 3, paragraph 1"),
            ("section", "Abstract", "Introduction, paragraph 1"),
            ("section", "Appendix B", "Appendix A.2, paragraph 1"),
            ("equation", "8", "Section 4.2, Equation (7)"),
            ("paragraph", "1", "Section 3, paragraph 12"),
            ("page", 1, "PDF p. 12"),
            ("section", "Section 1", "Section 11, paragraph 1"),
        ):
            self.assertTrue(self.conflict(field, value, locator), (field, value, locator))

    def test_places_are_compared_across_languages(self) -> None:
        for field, value, locator, expected in (
            ("section", "第三节", "第四节，第2段", True), ("section", "3", "第三节，第2段", False),
            ("section", "4", "PDF p. 1, 第3節、第1段落", True), ("section", "第3章", "第三章第二节", False),
            ("section", "附录A", "附录B", True), ("section", "引言", "结论", True), ("section", "引言", "Introduction", False),
            ("section", "제3장", "제4장", True), ("section", "3", "제3장 제2절", False), ("section", "4", "第3至5节", False),
            ("paragraph", "2", "第3节，第4段", True), ("equation", "(3)", "第3节，式(4)", True), ("equation", "3", "式（3）", False),
            ("page", 7, "第8页", True), ("page", 7, "7쪽", False), ("page", 7, "8ページ", True),
            ("section", "4.2 稳健性检验", "四、实证结果，4.2 稳健性检验", False), ("section", "Ⅲ. 실증분석", "제4장", True),
            ("section", "Ⅲ. 실증분석", "제3장", False), ("equation", "(3)", "第3節 (4)式", True),
            ("equation", "2", "式（3.1）～（3.4）", True), ("equation", "3.3", "式（3.1）～（3.4）", False), ("equation", "2", "Equations 1-3", False),
            ("equation", "2", "Equations (3.1)-(3.4)", True), ("equation", "A.2", "Equations (A.1) to (A.3)", False),
            ("section", "第2章第2节", "第2章第2节至第4节", False), ("section", "第2章第3节", "第2章第2节至第4节", False),
            ("section", "第3章第4节", "第2章第2节至第4节", True), ("section", "第2章第5节", "第2章第2节至第4节", True),
            ("section", "第2章第2节至第4节", "第3章第4节", True), ("section", "第2章第2节至第4节", "第2章第3节", False),
            ("equation", "2", "Equations (1)–(3a)", False), ("equation", "3a", "Equations (1)–(3a)", False), ("equation", "4", "Equations (1)–(3a)", True),
            ("page", 6, "第5—6页", False), ("page", 7, "第5—6页", True), ("equation", "第(3)式", "第3节，式(4)", True),
            ("section", "第一节", "第十一节", True),
            ("section", "第二章第二节", "第三章第二节", True), ("section", "第二章", "第三章第二节", True), ("section", "제2장 제2절", "제3장 제2절", True),
            ("section", "第三章第二节", "第三章第二节，第1段", False), ("section", "第二节", "第三章第二节", False), ("section", "第三章第二节", "第二节", False),
        ):
            with self.subTest(value=value, locator=locator):
                self.assertEqual(self.conflict(field, value, locator), expected)


if __name__ == "__main__":
    unittest.main()
