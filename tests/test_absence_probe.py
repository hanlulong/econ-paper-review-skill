#!/usr/bin/env python3
"""Tests for the search behind findings that say the paper leaves something out."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "econ-review" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
import generate_reports as REPORTS  # noqa: E402
import generate_verification as VERIFICATION  # noqa: E402
import validate_review as VALIDATOR  # noqa: E402


FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
CLAIM = "The paper never says whether the parameter theta is public."
COMPLAINT = "says the paper leaves something out"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


class AbsenceProbeTests(unittest.TestCase):
    def review(
        self, temporary: str, *, finalized: bool = False, version: str | None = None,
    ) -> Path:
        """Copy the sample review and add a claim that the manuscript itself refutes."""
        target = Path(temporary) / "review"
        shutil.copytree(FIXTURE, target)
        if not finalized:
            (target / "finalization.json").unlink()
        run = load(target / "run.json")
        run["finding_granularity"]["evidence_record_count"] += 1
        run["provenance"]["package_versions"] = {"econ-review": version} if version else {}
        save(target / "run.json", run)
        ledger = load(target / "findings.json")
        ledger["findings"][0]["evidence"].append({
            "id": "EVD-LOGIC-01-B", "type": "absence_scope", "representation": "checked_absence",
            "anchor_id": "ANC-03", "computation_id": None, "source_record_id": None,
            "source": "synthetic-paper.md", "locator": {"file": "synthetic-paper.md"},
            "content": CLAIM, "scope_checked": "the complete manuscript",
        })
        save(target / "findings.json", ledger)
        verification = load(target / "evidence" / "verification.json")
        verification["records"][0]["checks"].append({
            "evidence_id": "EVD-LOGIC-01-B", "check_type": "checked_absence", "result": "passed",
            "anchor_id": "ANC-03", "computation_id": None, "source_record_id": None,
            "notes": "The complete manuscript was searched.",
        })
        save(target / "evidence" / "verification.json", verification)
        return target

    def set_probe(self, target: Path, probe: dict | None, *, scope: str | None = None) -> None:
        ledger = load(target / "findings.json")
        finding = ledger["findings"][0]
        finding.pop("absence_probe", None)
        if probe is not None:
            finding["absence_probe"] = probe
        if scope is not None:
            finding["evidence"][-1]["scope_checked"] = scope
        save(target / "findings.json", ledger)

    def complaints(self, target: Path) -> list[str]:
        return [
            error for error in VALIDATOR.validate_review(target, strict_complete=True)
            if COMPLAINT in error or "absence" in error
        ]

    def test_false_absence_claim_without_a_search_is_stopped(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            self.set_probe(target, None, scope="x")
            errors = self.complaints(target)
            self.assertTrue(any("records no search" in error for error in errors), errors)
            self.assertTrue(any("scope_checked must name" in error for error in errors), errors)

    def test_search_shows_the_passage_that_answers_the_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            self.set_probe(target, {"terms": ["theta", "public"]})
            errors = self.complaints(target)
            self.assertEqual(len(errors), 1, errors)
            self.assertIn("LOGIC-01", errors[0])
            self.assertIn("is public, and", errors[0])

    def test_one_reason_covers_every_place_and_the_run_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            terms = ["theta", "parameter value", "SE"]
            groups, _unsearched = VALIDATOR.SourceQuery(target).absence_hits(terms)
            self.assertGreater(len(groups), 1)
            self.set_probe(target, {
                "terms": terms,
                "explained": [{
                    "locations": [group["location"].upper() for group in groups],
                    "reason": "These sentences name the parameter but do not say who observes it.",
                }],
            })
            errors = VALIDATOR.validate_review(target, strict_complete=True)
            self.assertEqual(
                [error for error in errors if "is not synchronized" not in error], []
            )

    def test_terms_that_never_appear_need_no_explanation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            self.set_probe(target, {"terms": ["survey", "questionnaire"]})
            self.assertEqual(self.complaints(target), [])

    def test_a_chinese_paper_is_searched_in_chinese(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            paper = target / "synthetic-paper.md"
            text = "# 边界情形\n\n参与人选择行动。两种行动的收益相等时，均衡行动仍是唯一的。\n"
            paper.write_text(text, encoding="utf-8")
            manifest = load(target / "evidence" / "source-manifest.json")
            manifest["sources"][0]["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
            save(target / "evidence" / "source-manifest.json", manifest)
            for terms, scope, expected in (
                (["tie", "indifferent"], "全文，含附录", "Search for the words that the paper itself uses"),
                (["收益相等", "无差异"], "全文，含附录", "两种行动的收益相等时"),
                (["无差异", "同分"], "全文", "scope_checked must name"),
                (["无差异", "同分"], "全文，含附录", ""),
            ):
                with self.subTest(terms=terms, scope=scope):
                    self.set_probe(target, {"terms": terms}, scope=scope)
                    errors = [error for error in self.complaints(target) if COMPLAINT in error]
                    self.assertEqual(len(errors), int(bool(expected)), errors)
                    self.assertIn(expected, "".join(errors))

    def test_malformed_probe_is_reported_and_does_not_crash(self) -> None:
        for probe in ({"terms": 3}, {"terms": ["theta", 4], "explained": "none"}, {"image_checks": 1}):
            with self.subTest(probe=probe), tempfile.TemporaryDirectory() as temporary:
                target = self.review(temporary)
                self.set_probe(target, probe)
                self.assertNotEqual(self.complaints(target), [])

    def test_image_only_exhibit_is_exempt_from_the_text_search(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            self.set_probe(target, {"image_checks": [{
                "exhibit": "Figure 3", "note": "The page image shows no units on either axis.",
            }]})
            self.assertEqual(self.complaints(target), [])
            self.set_probe(target, {"terms": ["survey"]})
            self.assertTrue(any(
                "absence_probe" in error for error in self.complaints(target)
            ), "one search term is not enough")

    def test_a_receipt_exempts_a_delivered_package_until_it_is_finalized_again(self) -> None:
        for version in (None, "0.3.3", "0.4.0"):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as temporary:
                target = self.review(temporary, finalized=True, version=version)
                delivered = VALIDATOR.validate_review(target)
                self.assertFalse(any(COMPLAINT in error for error in delivered), delivered)
                self.assertNotEqual(self.complaints(target), [])
                # A working copy without the receipt is a draft, although it has the PDF.
                (target / "finalization.json").unlink()
                self.assertTrue((target / "paper-review.pdf").exists())
                self.assertTrue(any(COMPLAINT in error for error in VALIDATOR.validate_review(target)))

    def test_citation_check_spares_a_delivered_package(self) -> None:
        for strict in (False, True):
            with self.subTest(strict=strict), tempfile.TemporaryDirectory() as temporary:
                target = self.review(temporary, finalized=True)
                with mock.patch.object(
                    VALIDATOR, "validate_checked_citations_are_reported",
                ) as check:
                    VALIDATOR.validate_review(target, strict_complete=strict)
                    self.assertIs(check.called, strict)

    def test_recorded_search_is_repeated_even_without_an_absence_row(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            self.set_probe(target, {"terms": ["theta", "public"]})
            ledger = load(target / "findings.json")
            ledger["findings"][0]["evidence"].pop()
            save(target / "findings.json", ledger)
            self.assertTrue(any("does not explain" in error for error in self.complaints(target)))

    def test_report_states_the_absence_and_the_audit_shows_the_search(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            self.set_probe(target, {
                "terms": ["survey", "questionnaire"],
                "explained": [{"locations": ["p. 3"], "reason": "This page names a survey of another country."}],
                "image_checks": [{"exhibit": "Table 3", "note": "The page image was read in full."}],
            }, scope="the main text, table notes, and Appendix B")
            ledger = load(target / "findings.json")
            finding = ledger["findings"][0]
            block = REPORTS.detail_block(1, finding)
            # The sentence stands outside the quotation, since the paper does not say it.
            self.assertRegex(block, rf"\n> .+\n\n{re.escape(CLAIM)}\n\n\*\*Concern\*\*:")
            for text in ("Checked:", "Searched for", "questionnaire", "Appendix B", "page image"):
                self.assertNotIn(text, block)
            audit = VERIFICATION.render(load(target / "evidence" / "verification.json"), ledger)
            self.assertIn(
                f"| LOGIC-01 | {CLAIM} | the main text, table notes, and Appendix B | survey; questionnaire "
                "| p. 3: This page names a survey of another country. "
                "| Table 3: The page image was read in full. |",
                audit,
            )

            # The generated comment passes the same contract as before.
            report = f"## Detailed Comments (1)\n\n{block}\n"
            errors: list[str] = []
            VALIDATOR.validate_comment_section_v3(
                report, "report.md", "Detailed Comments", [finding], errors
            )
            self.assertEqual(errors, [])

    def test_report_from_before_0_4_that_quotes_only_the_paper_still_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            finding = load(self.review(temporary) / "findings.json")["findings"][0]
        finding["evidence"][0]["content"] = "The labor-\nmarket action is unique."
        block = REPORTS.detail_block(1, finding)
        self.assertIn(f"> The labor-market action is unique.\n\n{CLAIM}\n", block)
        for text, valid in (
            (block, True), (block.replace(f"\n{CLAIM}\n", ""), True),
            (block.replace(CLAIM, "The paper never says this."), False),
        ):
            with self.subTest(valid=valid, text=text[:200]):
                errors: list[str] = []
                VALIDATOR.validate_comment_section_v3(
                    f"## Detailed Comments (1)\n\n{text}\n", "report.md", "Detailed Comments", [finding], errors,
                )
                self.assertEqual(not errors, valid, errors)

    def test_absence_is_stated_once(self) -> None:
        absence = {
            "id": "EVD-B", "type": "absence_scope", "representation": "checked_absence",
            "content": "[Checked absence] No cost is reported.", "scope_checked": "the full paper",
        }
        table = {
            "id": "EVD-A", "type": "table_cell", "representation": "composite_comparison",
            "content": "[Reviewer comparison] Table 2 lists wages. No cost is reported.",
        }
        self.assertEqual(REPORTS.relevant_evidence({"evidence": [absence]}), "No cost is reported.")
        self.assertEqual(
            REPORTS.relevant_evidence({"evidence": [table, absence]}), "Table 2 lists wages. No cost is reported.",
        )

    def test_absence_without_a_statement_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.review(temporary)
            self.set_probe(target, {"terms": ["survey", "questionnaire"]}, scope="the main text and notes")
            self.assertFalse(any("content must say what" in error for error in self.complaints(target)))
            ledger = load(target / "findings.json")
            ledger["findings"][0]["evidence"][-1]["content"] = None
            save(target / "findings.json", ledger)
            self.assertTrue(any("content must say what" in error for error in self.complaints(target)))

    def test_verification_audit_without_an_absence_search_is_unchanged(self) -> None:
        audit = VERIFICATION.render(
            load(FIXTURE / "evidence" / "verification.json"), load(FIXTURE / "findings.json"),
        )
        self.assertNotIn("Searches for omitted material", audit)
        self.assertEqual(audit, (FIXTURE / "evidence" / "verification.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
