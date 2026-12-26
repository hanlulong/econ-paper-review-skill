#!/usr/bin/env python3
"""Preflight shows everything that would stop finalization, and nothing else does."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "econ-review" / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
sys.path[:0] = [str(SCRIPTS), str(ROOT / "tests")]
import finalize_review as FINALIZER  # noqa: E402
import generate_fix_plan  # noqa: E402
import review_timing  # noqa: E402
import skill_version  # noqa: E402
import test_round_reconciliation as ROUND  # noqa: E402
import test_second_round as LATER  # noqa: E402
import validate_review as VALIDATOR  # noqa: E402

GENERATED = (
    "README.md", "report.md", "fix-plan.md", "editing-comments.md", "review-manifest.json",
    "paper-review.pdf", "finalization.json", "evidence/pdf-render-profile.json",
    "evidence/sources.md", "evidence/verification.md", "evidence/coverage.md",
)


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def contents(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*") if path.is_file()
    }


def change_quotation(target: Path, new: str) -> None:
    """Change the quoted manuscript sentence, its anchors, and every copy of it."""
    old = "The equilibrium action is unique for every parameter value."
    paper = target / "synthetic-paper.md"
    text = paper.read_text(encoding="utf-8")
    start, growth = text.index(old), len(new) - len(old)
    text = text.replace(old, new)
    paper.write_text(text, encoding="utf-8")
    manifest = read(target / "evidence" / "source-manifest.json")

    def digest(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    renamed = {manifest["sources"][0]["sha256"]: digest(text)}
    for anchor in manifest["anchors"]:
        for key in ("start_char", "end_char"):
            anchor[key] += growth if anchor[key] > start else 0
        renamed[anchor["content_sha256"]] = digest(text[anchor["start_char"]:anchor["end_char"]])
    write(target / "evidence" / "source-manifest.json", manifest)
    renamed[old] = json.dumps(new, ensure_ascii=False)[1:-1]
    for path in (*(target / "evidence").glob("*.json"), target / "findings.json", target / "run.json"):
        content = path.read_text(encoding="utf-8")
        for before, after in renamed.items():
            content = content.replace(before, after)
        path.write_text(content, encoding="utf-8")


def make_quick(target: Path) -> None:
    run = read(target / "run.json")
    run.update(mode="quick", requested_mode="quick", delivered_mode="quick")
    write(target / "run.json", run)
    for name in ("coverage.json", "candidates.json", "writing.json"):
        (target / "evidence" / name).unlink()


def add_prior_round(target: Path) -> None:
    folder = target / "evidence" / "prior-round"
    folder.mkdir()
    shutil.copy2(target / "findings.json", folder / "prior-findings.json")
    fingerprint = ROUND.digest(folder / "prior-findings.json")
    run = read(target / "run.json")
    review_id = run["review_id"]
    note = "Keep the correction narrow."
    write(folder / "review-actions.json", {
        "schema_version": "0.4",
        "kind": "econ-review-actions",
        "source_review_id": review_id,
        "source_review_fingerprint": fingerprint,
        "source_manuscripts": [{"path": "synthetic-paper.md", "sha256": None}],
        "exported_at": "2026-07-13T11:00:00Z",
        "entries": [
            ROUND.action_entry("LOGIC-01", "ready_for_recheck", note, "P0", 1),
            ROUND.action_entry("WRT-01", "ready_for_recheck", note, "P2", 2),
        ],
    })
    tasks = {
        "schema_version": "0.1",
        "kind": "econ-review-revision-tasks",
        "plan_id": "00000000-0000-4000-8000-000000000000",
        "source_review_id": review_id,
        "source_review_fingerprint": fingerprint,
        "generated_at": "2026-07-13T10:05:00Z",
        "all_comments_reviewed": True,
        "handoff_ready": True,
        "tasks": [
            ROUND.plan_task("LOGIC-01", "ready_for_recheck", note, "P0"),
            ROUND.plan_task("WRT-01", "ready_for_recheck", note, "P2"),
        ],
        "excluded": [],
    }
    tasks["plan_id"] = ROUND.HANDOFF.expected_plan_id(tasks)
    write(folder / "revision-tasks.json", tasks)
    write(target / "evidence" / "round-reconciliation.json", {
        "schema_version": "0.1",
        "review_id": review_id,
        "prior_review_id": review_id,
        "prior_findings_sha256": fingerprint,
        "review_actions_sha256": ROUND.digest(folder / "review-actions.json"),
        "revision_tasks_sha256": ROUND.digest(folder / "revision-tasks.json"),
        "agent_response_sha256": None,
        "plan_id": tasks["plan_id"],
        "records": [
            {
                "prior_finding_id": finding_id,
                "adjudicated_by": "reviewer",
                "outcome": "unchanged",
                "successor_finding_ids": [finding_id],
                "rationale": "The revised text leaves the point as it was.",
                "checks": [ROUND.check("failed")],
            }
            for finding_id in ("LOGIC-01", "WRT-01")
        ],
        "successor_consolidations": [],
        "new_finding_ids": [],
    })
    run["prior_round"] = {
        "prior_findings_path": "evidence/prior-round/prior-findings.json",
        "review_actions_path": "evidence/prior-round/review-actions.json",
        "revision_tasks_path": "evidence/prior-round/revision-tasks.json",
        "agent_response_path": None,
    }
    write(target / "run.json", run)


class PreflightTestCase(unittest.TestCase):
    def draft(self) -> Path:
        """Return the fixture as its reviewer leaves it: ledgers, no generated file."""
        temporary = Path(tempfile.mkdtemp(prefix="econ-review-preflight-test-"))
        self.addCleanup(shutil.rmtree, temporary, ignore_errors=True)
        target = temporary / "package"
        shutil.copytree(FIXTURE, target)
        for relative in GENERATED:
            (target / relative).unlink()
        run = read(target / "run.json")
        run["status"] = "draft"
        run["stage_status"]["delivery"] = "pending"
        run["verification_passed"] = False
        write(target / "run.json", run)
        return target

    def edit(self, target: Path, relative: str, change) -> None:
        value = read(target / relative)
        change(value)
        write(target / relative, value)

    def preflight(self, target: Path) -> list[str]:
        return FINALIZER.completion_preflight(target, renderer="reportlab")


class FreshPackageTests(PreflightTestCase):
    def finalize(self, target: Path) -> None:
        self.assertEqual(self.preflight(target), [])
        FINALIZER.finalize(target, renderer="reportlab")
        self.assertEqual(FINALIZER.check(target), [])

    def test_a_repair_may_take_minutes(self) -> None:
        target = self.draft()
        self.edit(target, "findings.json", lambda ledger: ledger["findings"][0]["fix"].update(effort="minutes"))
        self.assertEqual(self.preflight(target), [])

    def test_full_review_without_any_generated_file_finalizes(self) -> None:
        target = self.draft()
        before = contents(target)
        self.assertEqual(self.preflight(target), [])
        self.assertEqual(contents(target), before)
        self.finalize(target)
        run = read(target / "run.json")
        self.assertEqual(run["status"], "complete")
        self.assertEqual(run["stage_status"]["delivery"], "passed")
        self.assertIs(run["verification_passed"], True)

    def test_second_round_without_any_generated_file_finalizes(self) -> None:
        target = self.draft()
        add_prior_round(target)
        self.finalize(target)
        self.assertTrue((target / "evidence" / "round-reconciliation.md").is_file())

    def test_second_round_finalized_earlier_keeps_its_wording(self) -> None:
        target = self.draft()
        add_prior_round(target)
        self.finalize(target)
        path = target / "evidence" / "round-reconciliation.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nEarlier wording.\n", encoding="utf-8")
        for version, expected in ((skill_version.SKILL_VERSION, True), ("0.0.1", False)):
            with self.subTest(version=version):
                self.edit(target, "run.json", lambda run: run["provenance"][
                    "package_versions"].update({skill_version.PACKAGE_NAME: version}))
                self.assertIs(any(
                    "round-reconciliation.md is not synchronized" in error
                    for error in VALIDATOR.validate_review(target)
                ), expected)

    def test_second_round_reports_a_reconciliation_problem_once(self) -> None:
        target = self.draft()
        add_prior_round(target)
        self.edit(target, "evidence/round-reconciliation.json", lambda value: value["records"].pop())
        errors = self.preflight(target)
        self.assertTrue(any("WRT-01" in error for error in errors), errors)
        self.assertFalse(any("round-reconciliation.md" in error for error in errors), errors)

    def test_quick_review_with_a_writing_comment_finalizes_twice(self) -> None:
        for with_claims in (True, False):
            with self.subTest(with_claims=with_claims):
                target = self.draft()
                make_quick(target)
                if not with_claims:
                    (target / "evidence" / "claims.json").unlink()
                    self.edit(target, "run.json", lambda run: [
                        burden.update(triggers=[
                            {**trigger, "kind": "anchor", "ref": "ANC-01"}
                            for trigger in burden["triggers"]
                        ])
                        for burden in run["activated_burdens"]
                    ])
                self.finalize(target)
                first = contents(target)
                self.assertIn(b"They are not a complete copyedit.", first["editing-comments.md"])
                self.finalize(target)
                self.assertEqual(contents(target), first)

    def drop_writing_comments(self, target: Path) -> None:
        self.edit(target, "findings.json", lambda ledger: ledger.update(
            findings=[row for row in ledger["findings"] if row.get("report_channel") != "writing"],
        ))
        self.edit(target, "run.json", lambda run: (
            run["counts"].update(minor=0),
            run["finding_granularity"].update(
                unique_defect_count=1, occurrence_count=2, evidence_record_count=1,
            ),
        ))
        self.edit(target, "evidence/verification.json", lambda value: value.update(
            records=[row for row in value["records"] if row["finding_id"] != "WRT-01"],
        ))
        self.edit(target, "synthesis.json", lambda value: value.update(writing_finding_count=0))

    def test_quick_review_whose_writing_comments_are_gone_has_no_editing_report(self) -> None:
        target = self.draft()
        make_quick(target)
        self.finalize(target)
        opening = "This is a quick review. It looks for the main problems and does not list every one."
        self.assertIn(f"\n\n{opening}\n\n## Overall assessment", (target / "report.md").read_text(encoding="utf-8"))
        self.drop_writing_comments(target)
        self.assertEqual(self.preflight(target), [])
        self.assertTrue((target / "editing-comments.md").exists())  # The preflight changes nothing.
        self.finalize(target)
        self.assertFalse((target / "editing-comments.md").exists())
        self.assertNotIn("editing-comments.md", (target / "review-manifest.json").read_text(encoding="utf-8"))
        self.assertIn(
            f"\n\n{opening} It did not check the writing.\n\n## Overall assessment",
            (target / "report.md").read_text(encoding="utf-8"),
        )
        self.assertIn("This review did not check the writing.", (target / "README.md").read_text(encoding="utf-8"))

    def test_quick_review_keeps_an_opening_its_reviewer_wrote(self) -> None:
        target = self.draft()
        make_quick(target)
        (target / "editing-comments.md").write_text(
            "# Editing comments\n\nThe draft reads well.\n", encoding="utf-8"
        )
        FINALIZER.finalize(target, renderer="reportlab")
        self.drop_writing_comments(target)
        FINALIZER.finalize(target, renderer="reportlab")
        text = (target / "editing-comments.md").read_text(encoding="utf-8")
        self.assertIn("The draft reads well.", text)
        self.assertNotIn("not a complete copyedit", text)

    def test_strength_may_rest_on_a_claim_without_a_finding(self) -> None:
        def add_claim(value: dict) -> None:
            value["claim_families"].append({**value["claim_families"][0], "id": "CLM-77"})

        def support_strength(value: dict) -> None:
            row = next(row for row in value["support_mappings"] if row["target_type"] == "strength")
            row["claim_ids"] = ["CLM-77"]

        target = self.draft()
        make_quick(target)
        self.edit(target, "synthesis.json", support_strength)
        unknown = "synthesis support mapping references unknown claims: CLM-77"
        self.assertIn(unknown, self.preflight(target))
        self.edit(target, "evidence/claims.json", add_claim)
        self.finalize(target)

    def test_correct_text_is_neither_refused_nor_cut(self) -> None:
        # Each of these passed preflight in 0.3.3 and then stopped finalization,
        # or lost the request for industry clusters without a word.
        state = "Re-estimate Table 2 with standard errors clustered by state."
        industry = "Re-estimate Table 2 with standard errors clustered by industry."

        def edit_finding(ledger: dict) -> None:
            row = ledger["findings"][0]
            row["why_it_matters"] = "The wage-setting block: equations (3) to (5) inherits the tie."
            row["reader_effect"] = "Finding identical payoffs after the rule was written, readers doubt uniqueness."
            row["minimum_repair"] = row["fix"]["what"] = state
            row["fix"]["how"] = industry

        def edit_sections(writing: dict) -> None:
            rows = writing["section_audit"]
            rows.extend(copy.deepcopy(rows[0]) for _ in range(2 - len(rows)))
            rows[0]["section"] = "Section 3 | Proposition"
            rows[1]["section"] = "3. Proposition:"

        def edit_title(synthesis: dict) -> None:
            synthesis["principal_concerns"][0]["title"] += " "

        target = self.draft()
        self.edit(target, "findings.json", edit_finding)
        self.edit(target, "evidence/writing.json", edit_sections)
        self.edit(target, "synthesis.json", edit_title)
        change_quotation(target, "Household block: the labor-\nmarket equilibrium action is contem-\nporaneous and unique.")
        self.finalize(target)
        report = (target / "report.md").read_text(encoding="utf-8")
        self.assertIn(f"**Suggestions**: {state} {industry}", report)
        self.assertIn("> Household block: the labor-market equilibrium action is contem-poraneous and unique.", report)

    def test_unfinished_verification_is_not_marked_as_passed(self) -> None:
        target = self.draft()
        for mode in ("full", "quick"):
            if mode == "quick":
                make_quick(target)
            # The reviewer records the stage. Setting the flag by hand changes nothing.
            for stage, claimed in (("in_progress", False), ("bounded", True)):
                with self.subTest(mode=mode, stage=stage):
                    self.edit(target, "run.json", lambda run: (
                        run["stage_status"].update(verification=stage),
                        run.update(verification_passed=claimed),
                    ))
                    errors = self.preflight(target)
                    self.assertTrue(any(
                        error.startswith(f"stage_status.verification is '{stage}'; it must read 'passed'")
                        for error in errors
                    ), errors)
                    self.assertFalse(any("verification_passed=true" in error for error in errors), errors)

    def test_an_unverified_finding_keeps_verification_open(self) -> None:
        target = self.draft()
        self.edit(
            target, "findings.json",
            lambda ledger: ledger["findings"][0].update(verification="pending"),
        )
        errors = self.preflight(target)
        self.assertIn("finding LOGIC-01 has not passed verification", errors)
        self.assertIn("complete run requires passed verification for LOGIC-01", errors)
        self.assertFalse(any("verification_passed" in error for error in errors), errors)

    def test_an_open_stage_is_named(self) -> None:
        target = self.draft()
        self.edit(target, "run.json", lambda run: run["stage_status"].update(audit="pending"))
        self.assertTrue(any(
            error.startswith("stage_status.audit is 'pending'") for error in self.preflight(target)
        ))

    def test_preflight_leaves_a_running_delivery_timer_alone(self) -> None:
        target = self.draft()
        review_timing.start(target, "delivery")
        before = contents(target)
        self.assertEqual(
            FINALIZER.completion_preflight(target, renderer="reportlab", finalizing=True), [],
        )
        self.assertEqual(contents(target), before)

    def test_active_timer_is_reported_before_the_pdf_is_compiled(self) -> None:
        target = self.draft()
        review_timing.start(target, "audit")
        (error,) = self.preflight(target)
        self.assertIn("active stages: audit", error)
        self.assertIn(f"review_timing.py transition '{target}' --from-stage audit --to-stage delivery", error)
        with mock.patch.object(FINALIZER, "run_generators") as generators:
            with self.assertRaisesRegex(ValueError, "active stages: audit"):
                FINALIZER.finalize(target, renderer="reportlab")
        generators.assert_not_called()


class PreflightCommandTests(PreflightTestCase):
    """What the command line shows, and what it checks beyond the ledgers."""

    def run_command(self, target: Path, *options: str) -> tuple[int, str, str]:
        output, problems = io.StringIO(), io.StringIO()
        arguments = ["finalize_review.py", str(target), "--renderer", "reportlab", *options]
        with (
            mock.patch.object(sys, "argv", arguments),
            contextlib.redirect_stdout(output), contextlib.redirect_stderr(problems),
        ):
            try:
                code = FINALIZER.main()
            except SystemExit as exc:
                code = exc.code
        return code, output.getvalue(), problems.getvalue()

    def test_internal_ids_are_found_in_the_plan_and_the_round_document(self) -> None:
        target = self.draft()
        add_prior_round(target)
        self.edit(target, "findings.json", lambda ledger: ledger["findings"][0]["fix"].update(
            resolved_when="The rule at ANC-102 covers equality."))
        self.edit(target, "evidence/round-reconciliation.json", lambda value: value["records"][1].update(
            rationale="The revised text at ANC-103 leaves the point as it was."))
        errors = self.preflight(target)
        self.assertTrue(any(
            error.startswith("fix-plan.md, LOGIC-01 exposes") and "'ANC-102'" in error for error in errors
        ), errors)
        self.assertTrue(any(
            error.startswith("evidence/round-reconciliation.md, ") and "'ANC-103'" in error for error in errors
        ), errors)

    def test_preflight_builds_the_pdf_and_reports_each_layout_problem(self) -> None:
        target = self.draft()
        before = contents(target)
        real = FINALIZER.subprocess.run

        def layout_failure(command, **options):
            if "generate_pdf_report.py" in str(command[1]):
                self.assertNotIn(str(target), command)
                return mock.Mock(returncode=1, stdout="", stderr=(
                    "PDF report generation failed: lualatex: the PDF layout failed\n"
                    "- report.md, LOGIC-01: a line runs 30.00pt into the margin\n"
                    "- fix-plan.md, WRT-01: missing glyph\n"
                ))
            return real(command, **options)

        with mock.patch.object(FINALIZER.subprocess, "run", side_effect=layout_failure):
            errors = self.preflight(target)
        self.assertEqual(errors, [
            "report.md, LOGIC-01: a line runs 30.00pt into the margin",
            "fix-plan.md, WRT-01: missing glyph",
        ])
        self.assertEqual(contents(target), before)

    def test_preflight_names_characters_that_the_pdf_cannot_print(self) -> None:
        target = self.draft()
        self.edit(target, "findings.json", lambda ledger: ledger["findings"][0].update(
            why_it_matters="The ranking by ㊙ fails at equality."))
        for options in (["--preflight"], []):  # Finalizing without a preflight prints them too.
            with self.subTest(options=options):
                code, output, _problems = self.run_command(target, *options)
                self.assertEqual(code, 0)
                self.assertEqual(
                    len(re.findall(r"note: report\.md, LOGIC-01: .*㊙ \(U\+3299\)", output)), 1, output,
                )

    def test_a_letter_that_the_pdf_cannot_print_stops_the_review(self) -> None:
        target = self.draft()
        self.edit(target, "run.json", lambda run: run.update(paper_title="Migration and the กข System"))
        self.edit(target, "findings.json", lambda ledger: ledger["findings"][0].update(
            why_it_matters="The ranking by ก fails at equality."))
        errors = self.preflight(target)
        self.assertRegex(errors[0], r"^cover page \(run\.json\.paper_title\): .*ก \(U\+0E01\), ข")
        self.assertRegex(errors[1], r"^report\.md, LOGIC-01: .*ก \(U\+0E01\); quote a passage without it")

    def test_a_file_that_is_not_printed_stops_nothing(self) -> None:
        target = self.draft()
        (target / "writing-report.md").write_text("# Old report\n\nSee ANC-01.\n", encoding="utf-8")
        self.assertEqual(self.preflight(target), [])

    def test_the_folder_may_be_given_as_a_dot(self) -> None:
        target = self.draft().rename(Path(tempfile.mkdtemp(dir=self.draft().parent)) / "supporting")
        (target.parent / "my notes.txt").write_text("keep\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "finalize_review.py"), ".", "--preflight", "--renderer", "reportlab"],
            cwd=target, capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("unexpected root entries", result.stderr)

    def test_preflight_reports_files_that_block_the_delivery_folder(self) -> None:
        target = self.draft().rename(Path(tempfile.mkdtemp(dir=self.draft().parent)) / "supporting")
        self.assertEqual(self.run_command(target, "--preflight")[0], 0)
        (target.parent / "my notes.txt").write_text("keep\n", encoding="utf-8")
        self.edit(target, "run.json", lambda run: run["stage_status"].update(audit="pending"))
        code, _output, problems = self.run_command(target, "--preflight")
        self.assertEqual(code, 1)
        self.assertIn("unexpected root entries; move them before rebuilding: my notes.txt", problems)
        self.assertIn("stage_status.audit is 'pending'", problems)

    def test_one_problem_in_many_places_is_stated_once(self) -> None:
        errors = [
            *(f"evidence EVD-LOGIC-{number:02}-A source does not match anchor ANC-{number}" for number in range(1, 94)),
            "schema violation at evidence/claims.json.reader_map.2.claim_ids: [] should be non-empty",
            "schema violation at evidence/claims.json.reader_map.4.claim_ids: [] should be non-empty",
            "stage_status.audit is 'pending'",
        ]
        lines = FINALIZER.group_errors(errors)
        self.assertEqual(lines[0], "96 problems of 3 kinds; --all-errors lists each one")
        self.assertEqual(lines[1], (
            errors[0] + "\n  (92 more of the same kind: "
            "EVD-LOGIC-02-A, EVD-LOGIC-03-A, EVD-LOGIC-04-A, EVD-LOGIC-05-A, ...)"
        ))
        self.assertEqual(lines[2:], errors[93:])
        # Messages that say different things stay apart.
        different = [f"finding LOGIC-01 {text}" for text in ("has no title", "has no fix", "has no source")]
        self.assertEqual(FINALIZER.group_errors(different), different)

    def test_the_command_groups_problems_unless_asked_for_each(self) -> None:
        target = self.draft()

        def add_unverified(ledger: dict) -> None:
            first = ledger["findings"][0]
            for number in range(2, 7):
                ledger["findings"].append({
                    **copy.deepcopy(first), "id": f"LOGIC-0{number}", "verification": "pending",
                })

        self.edit(target, "findings.json", add_unverified)
        for options in (("--preflight",), ()):
            with self.subTest(options=options):
                _code, _output, short = self.run_command(target, *options)
                _code, _output, full = self.run_command(target, *options, "--all-errors")
                self.assertEqual(short.count("has not passed verification"), 1, short)
                self.assertIn("(4 more of the same kind: LOGIC-03, LOGIC-04, LOGIC-05, LOGIC-06)", short)
                self.assertEqual(full.count("has not passed verification"), 5, full)

    def test_a_review_from_an_earlier_release_meets_every_rule_when_finalized_again(self) -> None:
        target = self.draft()
        FINALIZER.finalize(target, renderer="reportlab")

        def add_absence_without_a_search(ledger: dict) -> None:
            row = ledger["findings"][0]
            row["evidence"].append({
                **row["evidence"][0], "id": "EVD-LOGIC-01-B", "type": "absence_scope",
                "representation": "checked_absence", "anchor_id": "ANC-03",
                "scope_checked": "Sections 1 to 3 were searched for a tie-breaking rule.",
            })

        def add_check(value: dict) -> None:
            checks = value["records"][0]["checks"]
            checks.append({
                **checks[0], "evidence_id": "EVD-LOGIC-01-B", "check_type": "checked_absence",
                "anchor_id": "ANC-03",
            })

        self.edit(target, "findings.json", add_absence_without_a_search)
        self.edit(target, "evidence/verification.json", add_check)
        self.edit(target, "run.json", lambda run: run["finding_granularity"].update(evidence_record_count=3))
        self.edit(target, "run.json", lambda run: run["provenance"]["package_versions"].pop(
            skill_version.PACKAGE_NAME))
        # The 0.3.3 receipt covers these bytes.
        self.edit(target, "finalization.json", lambda value: value["artifacts"].update(
            FINALIZER.artifact_hashes(target)))
        self.assertEqual(FINALIZER.check(target), [])
        self.assertEqual(self.run_command(target, "--check")[0], 0)
        _code, output, first = self.run_command(target, "--preflight")
        self.assertIn("absence_probe", first)
        self.assertIn("another release of econ-review finalized this review, and it stays valid", output)
        # Without the receipt, as after a failed attempt, the answer is the same.
        (target / "finalization.json").unlink()
        self.assertEqual(self.run_command(target, "--preflight")[2], first)
        self.assertIn("absence_probe", self.run_command(target)[2])

    def test_the_check_of_an_older_pdf_says_how_to_make_a_new_one(self) -> None:
        target = self.draft()
        FINALIZER.finalize(target, renderer="reportlab")
        with (target / "paper-review.pdf").open("ab") as handle:
            handle.write(b"% made with an older report template\n")
        code, _output, errors = self.run_command(target, "--check")
        self.assertEqual(code, 1)
        self.assertIn("Run finalize_review.py on this folder again, without --check, to make a new PDF", errors)
        self.assertEqual(self.run_command(target)[0], 0)
        self.assertEqual(self.run_command(target, "--check")[0], 0)


class FailingStateTests(PreflightTestCase):
    """Each state passed the 0.3.3 preflight and then failed, or hid its finding."""

    @staticmethod
    def second_finding(ledger: dict) -> dict:
        return next(row for row in ledger["findings"] if row["id"] == "WRT-01")

    def test_each_failing_state_names_its_finding(self) -> None:
        def field(finding_id: str, change):
            def edit(ledger: dict) -> None:
                change(next(row for row in ledger["findings"] if row["id"] == finding_id))
            return edit

        def share_publishability(ledger: dict) -> None:
            for row in ledger["findings"]:
                row["fix"]["publishability"] = "The result can be read without a caveat."

        states = {
            "meta opening": (
                field("LOGIC-01", lambda row: row.update(
                    why_it_matters="The concern is that the ranking fails at equality.")),
                ("LOGIC-01", "the concern is"),
            ),
            "boilerplate": (
                field("LOGIC-01", lambda row: row.update(
                    why_it_matters="As written, the ranking fails at equality.")),
                ("LOGIC-01", "As written,"),
            ),
            "shared payoff": (share_publishability, ("LOGIC-01", "WRT-01", "duplicate payoff")),
            "line break in title": (
                field("WRT-01", lambda row: row.update(title="One\n\n**Two**: words")),
                ("WRT-01", "title must be one line"),
            ),
            "blank repair": (
                field("WRT-01", lambda row: (
                    row.update(minimum_repair=" "), row["fix"].update(what=" ", how=" "))),
                ("WRT-01", "what or how"),
            ),
            "internal ID in prose": (
                field("LOGIC-01", lambda row: row.update(
                    why_it_matters="The step at ANC-102 fails at equality.")),
                ("LOGIC-01", "'ANC-102'"),
            ),
            "generic completion text": (
                field("LOGIC-01", lambda row: row["fix"].update(
                    resolved_when="The paper implements this repair.")),
                ("LOGIC-01", "generic completion boilerplate"),
            ),
            "dismissed prerequisite": (
                lambda ledger: (
                    ledger["findings"].append({
                        **copy.deepcopy(self.second_finding(ledger)),
                        "id": "WRT-09", "status": "dismissed",
                    }),
                    self.second_finding(ledger)["fix"].update(dependencies=["WRT-09"]),
                ),
                ("WRT-01", "depends on dismissed WRT-09"),
            ),
        }
        for label, (edit, expected) in states.items():
            with self.subTest(state=label):
                target = self.draft()
                self.edit(target, "findings.json", edit)
                errors = self.preflight(target)
                self.assertTrue(
                    any(all(text in error for text in expected) for error in errors), errors
                )

    def test_essential_item_may_not_wait_for_a_lower_priority_one(self) -> None:
        ledger = read(FIXTURE / "findings.json")
        first, second = copy.deepcopy(ledger["findings"][0]), copy.deepcopy(ledger["findings"][0])
        first.update(severity="major")
        first["fix"]["dependencies"] = ["LOGIC-02"]
        second.update(
            id="LOGIC-02", severity="major", essential=False, decision_role="posture_material",
            importance_rank=2,
        )
        ledger["findings"] = [first, second]
        target = self.draft()
        write(target / "findings.json", ledger)
        self.assertTrue(any(
            "finding LOGIC-01 depends on lower-priority LOGIC-02" in error
            for error in VALIDATOR.validate_review(target)
        ))

    def test_a_package_finalized_earlier_keeps_its_plan_order(self) -> None:
        def edit(ledger: dict) -> None:
            first = ledger["findings"][0]
            for finding_id, status in (("LOGIC-02", "open"), ("LOGIC-03", "dismissed")):
                ledger["findings"].append({
                    **copy.deepcopy(first), "id": finding_id, "status": status,
                    "essential": False, "decision_role": "posture_material",
                    "severity": "major",
                })
            first["severity"] = "major"
            first["fix"]["dependencies"] = ["LOGIC-02", "LOGIC-03"]

        target = self.draft()
        shutil.copy2(FIXTURE / "finalization.json", target / "finalization.json")
        self.edit(target, "findings.json", edit)
        expected = [
            "finding LOGIC-01 depends on lower-priority LOGIC-02",
            "finding LOGIC-01 depends on dismissed LOGIC-03",
        ]
        for version, count in ((skill_version.SKILL_VERSION, 2), ("0.0.1", 0)):
            with self.subTest(version=version):
                self.edit(target, "run.json", lambda run: (
                    run.update(status="complete"),
                    run["provenance"]["package_versions"].update({"econ-review": version}),
                ))
                errors = VALIDATOR.validate_review(target)
                found = [text for text in expected if any(text in error for error in errors)]
                self.assertEqual(len(found), count, errors)

    def test_a_new_review_cannot_contradict_its_own_recommendation(self) -> None:
        target = self.draft()
        findings, synthesis, run = (
            read(target / name) for name in ("findings.json", "synthesis.json", "run.json")
        )
        run["target"]["venue"] = "Journal of Examples"

        def drop_concerns(value: dict) -> None:
            value["principal_concerns"] = []
            value["support_mappings"] = [row for row in value["support_mappings"] if row["target_id"] != "PC-01"]

        cases = (
            (lambda f, s: s.update(review_posture="accept"),
             "recommends Accept while critical or major findings are open: LOGIC-01"),
            (lambda f, s: (s.update(review_posture="reject"), drop_concerns(s)),
             "recommends Reject but names no principal concern"),
            (lambda f, s: f["findings"][0].update(severity="major", decision_role="polish"),
             "finding LOGIC-01 is major but its decision_role is polish"),
            (lambda f, s: f["findings"][0].update(severity="info", decision_role="posture_material"),
             "finding LOGIC-01 is info but its decision_role is posture_material"),
        )
        shutil.copy2(FIXTURE / "finalization.json", target / "finalization.json")
        for change, expected in cases:
            draft = copy.deepcopy((findings, synthesis))
            change(*draft)
            write(target / "findings.json", draft[0])
            write(target / "synthesis.json", draft[1])
            for version, found in ((skill_version.SKILL_VERSION, True), ("0.0.1", False)):
                with self.subTest(expected=expected, version=version):
                    run["status"] = "complete"
                    run["provenance"]["package_versions"].update({"econ-review": version})
                    write(target / "run.json", run)
                    errors = VALIDATOR.validate_review(target)
                    self.assertEqual(any(expected in error for error in errors), found, errors)

    def test_a_sound_paper_can_be_rejected_for_its_contribution(self) -> None:
        """The ground is an ordinary finding, and no file has to call the paper wrong."""
        review = Path(tempfile.mkdtemp(prefix="econ-review-contribution-")).resolve() / "review"
        self.addCleanup(shutil.rmtree, review.parent, ignore_errors=True)
        package = review / "supporting"
        shutil.copytree(LATER.EXAMPLES / "quick", package)
        claim = "The equilibrium action is unique whenever the two payoffs differ."
        LATER.revise(package, "The equilibrium action is unique for every parameter value.", claim)
        ledger, synthesis, run, claims = (
            read(package / name)
            for name in ("findings.json", "synthesis.json", "run.json", "evidence/claims.json")
        )
        row = ledger["findings"][0]
        row.update(
            title="The result is a small step for a general-interest journal",
            decision_role="potentially_dispositive", essential=True, repairability="no_clear_fix",
            dimension="contribution", critique_basis="contribution_or_positioning", support_state="supported",
            issue="The proposition is correct, but it follows in one line from the payoffs in Section 1.",
            why_it_matters="A general-interest journal expects a result that readers cannot see from the setup.",
            reader_effect="The signaling setting does not change the comparison of the two payoffs.",
            evidence_boundary="This comment concerns only what the result adds.",
            minimum_repair="Derive a result that needs the signaling model, or submit the note to a field journal.",
            related_locations=["Section 3 proposition"],
        )
        row["evidence"][0]["content"] = claim
        row["counterargument"].update(author_reply="The setting is new.", notes="The parameter is public.")
        row["confidence"]["would_change_my_mind"] = "A result that holds only because the action is a signal."
        row["fix"].update(
            what=row["minimum_repair"], how="Let the parameter be private and show how the chosen action changes.",
            strategy="other", patch=None, effort="not-estimable", claim_narrowing_alternative=None,
            current_design_can_support_primary_fix=False,
            publishability="Matches the size of the result to the audience of the journal.",
            resolved_when="The paper has a result that depends on the signal, or goes to a field journal.",
        )
        run["target"] = {"venue": "Review of Examples", "tier": "top-general"}
        run["counts"]["essential"] = 1
        run["finding_granularity"]["occurrence_count"] = 1
        claims["claim_families"][0]["canonical_supported_claim"] = claim
        rationale = "The proposition is correct, and the recommendation rests only on the size of the contribution."
        synthesis.update(
            overall_assessment="The note shows when the chosen action is unique, and its argument is correct.",
            review_posture="reject", posture_rationale=rationale, upgrade_conditions=[],
            convincingness="The argument is convincing as stated.",
        )
        synthesis["principal_concerns"][0].update(
            title="The contribution is small for this journal", decision_effect="potentially_dispositive",
            repairability="no_clear_fix", rationale="The result can be read directly from the payoffs.",
            upgrade_condition=row["minimum_repair"],
        )
        synthesis["support_mappings"] = [
            mapping for mapping in synthesis["support_mappings"] if mapping["target_type"] != "upgrade_condition"
        ]
        for mapping in synthesis["support_mappings"]:
            source = synthesis["principal_concerns"][0] if mapping["target_id"] else synthesis
            field = mapping["target_type"].replace("principal_concern_upgrade", "upgrade_condition")
            if mapping["target_type"] != "strength":
                mapping["statement"] = source[field.replace("principal_concern_", "")]
        for name, value in (
            ("findings.json", ledger), ("synthesis.json", synthesis), ("run.json", run), ("evidence/claims.json", claims),
        ):
            write(package / name, value)
        result = LATER.finalize(package)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = (review / "reports/referee-report.md").read_text(encoding="utf-8")
        self.assertIn(f"**Recommendation**: Reject\n\n{rationale}\n\n## Issues that could prevent publication\n", report)
        self.assertIn("### 1. The contribution is small for this journal\n", report)
        for false_here in ("not yet supported", "not yet fully supported", "can change the results"):
            self.assertNotIn(false_here, report)

    def test_preflight_notes_a_recommendation_to_check_again(self) -> None:
        notes = FINALIZER.posture_notes
        named, unnamed = ({"target": {"venue": venue, "tier": "unspecified"}} for venue in ("Journal of Examples", None))

        def synthesis(posture: str, *repairs: str) -> dict:
            return {"review_posture": posture, "principal_concerns": [{"repairability": value} for value in repairs]}

        repairable = synthesis("reject", "claim_narrowing", "within_current_design")
        self.assertIn("every principal concern can be repaired", " ".join(notes(named, repairable)))
        self.assertEqual(notes(named, synthesis("reject", "claim_narrowing", "additional_analysis")), [])
        self.assertIn("records no recommendation", " ".join(notes(named, synthesis("not_assessed", "redesign"))))
        self.assertEqual(notes(unnamed, synthesis("not_assessed", "redesign")), [])

        minor, major = ([{"id": "DATA-01", "severity": severity}] for severity in ("minor", "major"))
        rejected = {"review_posture": "reject", "principal_concerns": [
            {"repairability": "redesign", "finding_ids": ["DATA-01"]},
        ]}
        self.assertIn("no comment behind its principal concerns is critical or major", " ".join(notes(named, rejected, minor)))
        self.assertEqual(notes(named, rejected, major), [])
        # A comment that the author set aside may carry the Reject beside a minor concern.
        cited = {**rejected, "support_mappings": [
            {"target_type": "posture_rationale", "claim_ids": ["CLM-01"], "finding_ids": ["DATA-02"]},
        ]}
        self.assertEqual(notes(named, cited, minor, [{"id": "DATA-02", "severity": "major"}]), [])
        self.assertIn("the author set aside a critical or major comment", " ".join(notes(named, synthesis("accept"), [], major)))
        self.assertEqual(notes(named, synthesis("accept"), [], minor), [])

    def test_preflight_points_to_repeated_repair_text_without_failing(self) -> None:
        def edit(ledger: dict) -> None:
            first, second = ledger["findings"]
            first["minimum_repair"] = "State the tie rule in Proposition 1 and in its proof."
            first["fix"]["how"] = "Add the tie rule to Proposition 1, its proof, and the summary."
            second["minimum_repair"] = "Define the action set and the payoffs."
            second["fix"]["how"] = "Define the action set. Use one name for it. Use one name in Section 2."

        target = self.draft()
        self.edit(target, "findings.json", edit)
        output = io.StringIO()
        arguments = ["finalize_review.py", str(target), "--preflight", "--renderer", "reportlab"]
        with mock.patch.object(sys, "argv", arguments), contextlib.redirect_stdout(output):
            self.assertEqual(FINALIZER.main(), 0)
        notes = [line for line in output.getvalue().splitlines() if line.startswith("note: ")]
        self.assertEqual(len(notes), 3, notes)
        self.assertIn("LOGIC-01: the report prints both 'State the tie rule", notes[0])
        self.assertIn("WRT-01: the report leaves out 'Define the action set.'", notes[1])
        # Section 2 may be one of several places, so both sentences are printed.
        self.assertIn("WRT-01: the report prints both 'Use one name for it.' and", notes[2])

    def test_preflight_notes_two_texts_for_one_passage(self) -> None:
        passage = "Output falls at every horizon and stays low."
        text = "Output falls in the first four periods. The cumulative response is positive."
        cases = (
            # quotation in the copyedit list, its correction, whether the two texts disagree
            (passage, "Output falls in the first four periods.", True),
            (passage, text, False),
            ("$Output$ falls at every horizon", "Output falls at first", True),
            ("stays low", "remains low", False),  # Two words may stand in several places.
            ("Debt rises at every horizon.", "Debt rises.", False),
        )
        for quote, correction, noted in cases:
            with self.subTest(quote=quote, correction=correction):
                target = self.draft()
                self.edit(target, "findings.json", lambda ledger: ledger["findings"][0]["fix"].update(
                    patch={"before": passage, "after": text},
                ))
                self.edit(target, "evidence/writing.json", lambda value: value["mechanics"][0]["occurrences"][0].update(
                    quote=quote, correction=correction,
                ))
                notes = [note for note in FINALIZER.wording_notes(target) if "two different texts" in note]
                self.assertEqual(len(notes), int(noted), notes)
                if noted:
                    self.assertIn("LOGIC-01 and WRT-01", notes[0])

    def test_a_chinese_paper_title_is_accepted(self) -> None:
        run, ledger = read(FIXTURE / "run.json"), read(FIXTURE / "findings.json")
        for title, accepted in (("数字金融与企业创新", True), ("환율 변동과 수출", True), ("金融", False)):
            errors = FINALIZER.readiness_errors(FIXTURE, {**run, "paper_title": title}, ledger)
            self.assertEqual(not any("clean run.json.paper_title" in error for error in errors), accepted, errors)

    def test_replacement_notes_read_a_chinese_paper(self) -> None:
        def notes(before: str, after: str, quote: str = "", correction: str = "") -> list[str]:
            return FINALIZER.replacement_notes(
                [{"id": "LOGIC-01", "fix": {"patch": {"before": before, "after": after}}}],
                {"mechanics": [{"finding_ids": ["WRT-01"], "occurrences": [{"quote": quote, "correction": correction}]}]},
            )

        passage = "对于任意参数取值，均衡行动都是唯一的。"
        self.assertEqual(notes(passage, "Unique away from the boundary."), [
            f"LOGIC-01: the replacement for '{passage}' is in English; write it in the language of the paper",
        ])
        for before, after in ((passage, "内部均衡唯一。"), (passage, "GDP"), ("The 户口 system matters.", "The system matters.")):
            self.assertEqual(notes(before, after), [], (before, after))
        two_texts = notes(passage, "均衡行动可能不唯一。", "均衡行动都是\n唯一的", "均衡行动皆唯一")
        self.assertEqual(len(two_texts), 1, two_texts)
        self.assertIn("LOGIC-01 and WRT-01: the review offers two different texts", two_texts[0])

    def test_preflight_notes_a_closing_sentence_that_becomes_a_refrain(self) -> None:
        target = self.draft()
        ledger = read(target / "findings.json")
        row = ledger["findings"][0]
        limits = ("prices", "wages", "hours")
        ledger["findings"] = [
            {**copy.deepcopy(row), "id": f"LOGIC-0{number}",
             "evidence_boundary": f"The proof covers the interior; it does not cover {limit}."}
            for number, limit in enumerate(limits, start=1)
        ]
        write(target / "findings.json", ledger)
        notes = FINALIZER.wording_notes(target)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("3 of 3 comments close the Concern with the same pattern", notes[0])
        # Two such comments are not a refrain.
        ledger["findings"][0]["evidence_boundary"] = "The supplement gives no tie rule."
        write(target / "findings.json", ledger)
        self.assertEqual(FINALIZER.wording_notes(target), [])

    def test_problems_of_every_kind_are_reported_together(self) -> None:
        target = self.draft()

        def edit(ledger: dict) -> None:
            ledger["findings"][0]["why_it_matters"] = "The step at ANC-102 fails at equality."
            ledger["findings"][1]["fix"]["resolved_when"] = "The paper implements this repair."

        self.edit(target, "findings.json", edit)
        self.edit(target, "run.json", lambda run: run["stage_status"].update(audit="pending"))
        errors = self.preflight(target)
        position = {
            name: next(index for index, error in enumerate(errors) if text in error)
            for name, text in {
                "structured": "requires stage 'audit' to be passed",
                "report": "finding LOGIC-01 exposes an internal source",
                "plan": "WRT-01 fix.resolved_when uses generic completion boilerplate",
            }.items()
        }
        self.assertLess(position["structured"], min(position["report"], position["plan"]))
        # Nothing about the files that could not be written, or their contents.
        for text in ("missing", "is not referenced", "does not exist"):
            self.assertFalse(any(text in error for error in errors), errors)

    def test_text_that_tex_refuses_is_reported_only_when_tex_writes_the_pdf(self) -> None:
        import generate_pdf_report
        import latex_pdf_renderer

        target = self.draft()
        self.edit(target, "findings.json", lambda ledger: ledger["findings"][0].update(
            why_it_matters="The ranking $u(a) \\not\\geq u(b)$ holds at equality."))
        healthy = ("lualatex", ())
        with mock.patch.object(generate_pdf_report, "_latex_is_available", return_value=True):
            with mock.patch.object(latex_pdf_renderer, "select_healthy_renderer", return_value=healthy):
                errors = FINALIZER.completion_preflight(target)
            self.assertTrue(any(
                "report.md, LOGIC-01: unsafe TeX command \\not" in error for error in errors
            ), errors)
            with mock.patch.object(latex_pdf_renderer, "select_healthy_renderer", return_value=(None, ())):
                # A trial PDF would use the TeX of this machine.
                self.assertEqual(FINALIZER.completion_preflight(target, finalizing=True), [])
        self.assertEqual(self.preflight(target), [])

    def test_resolved_prerequisite_no_longer_blocks_the_plan(self) -> None:
        def edit(ledger: dict) -> None:
            closed = {**copy.deepcopy(ledger["findings"][0]), "id": "LOGIC-05", "status": "resolved"}
            ledger["findings"][0]["fix"]["dependencies"] = ["LOGIC-05"]
            ledger["findings"].append(closed)

        target = self.draft()
        self.edit(target, "findings.json", edit)
        errors = self.preflight(target)
        self.assertFalse(any("generate_fix_plan" in error or "depend" in error for error in errors), errors)
        plan = generate_fix_plan.render(target)
        self.assertNotIn("**Dependencies:**", plan)
        self.assertNotIn("LOGIC-05", plan)


class InconclusiveFindingTests(PreflightTestCase):
    def errors_for(self, change) -> list[str]:
        target = self.draft()

        def edit(ledger: dict) -> None:
            row = ledger["findings"][0]
            row["support_state"] = "inconclusive_from_text"
            change(row)

        self.edit(target, "findings.json", edit)
        return [error for error in self.preflight(target) if "inconclusive_from_text" in error]

    def test_recorded_evidence_boundary_is_enough(self) -> None:
        self.assertEqual(self.errors_for(lambda row: None), [])

    def test_checked_absence_is_enough(self) -> None:
        def change(row: dict) -> None:
            row.pop("evidence_boundary")
            row["evidence"].append({
                **row["evidence"][0], "id": "EVD-LOGIC-01-B", "type": "absence_scope",
                "representation": "checked_absence",
                "scope_checked": "Sections 1 to 3 were searched for a tie-breaking rule.",
            })
        self.assertEqual(self.errors_for(change), [])

    def test_an_unexplained_doubt_is_refused(self) -> None:
        errors = self.errors_for(lambda row: row.pop("evidence_boundary"))
        self.assertEqual(len(errors), 1)
        self.assertIn("finding LOGIC-01", errors[0])
        self.assertIn("evidence_boundary", errors[0])


class BrokenLedgerTests(PreflightTestCase):
    def test_a_null_array_never_crashes_and_names_its_field(self) -> None:
        def arrays(value: object, path: tuple = ()):
            if isinstance(value, dict):
                for key, child in value.items():
                    yield from arrays(child, path + (key,))
            elif isinstance(value, list):
                yield path
                if value:
                    yield from arrays(value[0], path + (0,))

        target = self.draft()
        checked = 0
        for relative in VALIDATOR.PACKAGE_SCHEMAS:
            path = target / relative
            if not path.is_file():
                continue
            original = path.read_text(encoding="utf-8")
            for location in arrays(json.loads(original)):
                value = json.loads(original)
                parent = value
                for key in location[:-1]:
                    parent = parent[key]
                parent[location[-1]] = None
                path.write_text(json.dumps(value), encoding="utf-8")
                errors = VALIDATOR.validate_review(target, strict_complete=True)
                name = ".".join(map(str, location))
                self.assertTrue(any(name in error for error in errors), (relative, name, errors))
                self.assertFalse(any("internal error" in error for error in errors), errors)
                checked += 1
            path.write_text(original, encoding="utf-8")
        self.assertGreater(checked, 150)

    def test_preflight_reports_a_null_array_in_every_ledger_it_reads_itself(self) -> None:
        for relative, key in (
            ("findings.json", "findings"), ("run.json", "activated_burdens"),
            ("evidence/source-manifest.json", "sources"), ("evidence/claims.json", "claim_families"),
        ):
            with self.subTest(relative=relative):
                target = self.draft()
                self.edit(target, relative, lambda value: value.update({key: None}))
                errors = self.preflight(target)
                self.assertTrue(any(
                    error.startswith(f"schema violation at {relative}.{key}") for error in errors
                ), errors)
                self.assertFalse(any("Traceback" in error for error in errors), errors)

    def test_a_crash_without_a_schema_error_is_called_internal(self) -> None:
        target = self.draft()
        with mock.patch.object(
            VALIDATOR, "validate_quick_exhibit_boundaries", side_effect=KeyError("gone"),
        ):
            errors = VALIDATOR.validate_review(target)
        self.assertTrue(any(
            error.startswith("internal error: cross-file checks stopped at")
            and "KeyError" in error for error in errors
        ), errors)

    def test_an_unusable_file_hides_the_errors_that_follow_from_it(self) -> None:
        for relative in ("evidence/source-manifest.json", "evidence/coverage.json"):
            for broken in (True, False):
                with self.subTest(relative=relative, broken=broken):
                    target = self.draft()
                    if broken:
                        (target / relative).write_text("{,}\n", encoding="utf-8")
                    else:
                        (target / relative).unlink()
                    errors = self.preflight(target)
                    self.assertTrue(all(relative in error for error in errors), errors)
                    self.assertEqual(len(errors), 1, errors)

    def test_a_renamed_coverage_unit_is_reported_once_with_the_known_names(self) -> None:
        target = self.draft()
        self.edit(
            target, "evidence/coverage.json",
            lambda value: value["units"][0].update(id="whole-paper"),
        )
        errors = [error for error in self.preflight(target) if "source inventory" in error]
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("unknown coverage unit paper in", errors[0])
        self.assertIn("known units: whole-paper", errors[0])


if __name__ == "__main__":
    unittest.main()
