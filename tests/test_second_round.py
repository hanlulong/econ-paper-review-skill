#!/usr/bin/env python3
"""Real later rounds, finalized from the full example package.

Round 1 has a major comment and a copyedit. The author sets the major comment
aside, puts the copyedit off, and changes another sentence. Round 2 must be able
to say so truthfully, and round 3 must not bring the closed comment back.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "econ-review" / "scripts"
EXAMPLES = ROOT / "econ-review" / "assets" / "examples"
sys.path[:0] = [str(SCRIPTS), str(ROOT / "tests")]
import create_delivery as DELIVERY  # noqa: E402
import finalize_review as FINALIZER  # noqa: E402
import generate_reports as REPORTS  # noqa: E402
import round_reconciliation as RECONCILE  # noqa: E402
import test_round_reconciliation as ROUND  # noqa: E402
import validate_review as VALIDATOR  # noqa: E402

LEDGER = "evidence/round-reconciliation.json"
SET_ASIDE = "The co-author wants to keep the general wording."


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def contents(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def finalize(package: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "finalize_review.py"), str(package), "--renderer", "reportlab"],
        capture_output=True, text=True, encoding="utf-8",
    )


def start(package: Path, finished: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "round_reconciliation.py"), str(package), "--start", str(finished)],
        capture_output=True, text=True, encoding="utf-8",
    )


def decide(review: Path, decisions: dict[str, tuple[str, str, str | None]]) -> None:
    """Save the two files that the author exports from Review Desk."""
    ledger_path = review / "supporting" / "findings.json"
    findings = {row["id"]: row for row in read(ledger_path)["findings"]}
    entries = [
        ROUND.action_entry(finding_id, disposition, note, priority, serial)
        for serial, (finding_id, (disposition, note, priority)) in enumerate(decisions.items(), start=1)
    ]
    binding = {
        "source_review_id": "example-full-001",
        "source_review_fingerprint": ROUND.digest(ledger_path),
    }
    write(review / "example-full-001-review-actions.json", {
        "schema_version": "0.4", "kind": "econ-review-actions", **binding,
        "source_manuscripts": [{"path": "paper.md", "sha256": None}],
        "exported_at": "2026-07-13T11:00:00Z", "entries": entries,
    })
    tasks: dict[str, list[dict]] = {"tasks": [], "excluded": []}
    for finding_id, (disposition, note, priority) in decisions.items():
        kind = "excluded" if disposition in {"not_relevant", "not_addressable", "deferred"} else "tasks"
        row = (
            ROUND.excluded_task(finding_id, disposition, note) if kind == "excluded"
            else ROUND.plan_task(finding_id, disposition, note, priority)
        )
        tasks[kind].append({**row, "title": findings[finding_id]["title"]})
    plan = {
        "schema_version": "0.1", "kind": "econ-review-revision-tasks", "plan_id": "", **binding,
        "generated_at": max(entry["updated_at"] for entry in entries),
        "all_comments_reviewed": True, "handoff_ready": True, **tasks,
    }
    plan["plan_id"] = ROUND.HANDOFF.expected_plan_id(plan)
    write(review / "revision-tasks.json", plan)


def revise(package: Path, old: str, new: str) -> None:
    """Change one passage of the paper and rebind every anchor to it."""
    paper = package / "sources" / "paper.md"
    text = paper.read_text(encoding="utf-8")
    position, growth = text.index(old), len(new) - len(old)
    text = text.replace(old, new)
    paper.write_text(text, encoding="utf-8", newline="\n")
    manifest = read(package / "evidence" / "source-manifest.json")

    def digest(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    renamed = {manifest["sources"][0]["sha256"]: digest(text)}
    for anchor in manifest["anchors"]:
        for key in ("start_char", "end_char"):
            anchor[key] += growth if anchor[key] > position else 0
        renamed[anchor["content_sha256"]] = digest(text[anchor["start_char"]:anchor["end_char"]])
    write(package / "evidence" / "source-manifest.json", manifest)
    for path in (*(package / "evidence").glob("*.json"), package / "run.json"):
        value = path.read_text(encoding="utf-8")
        for before, after in renamed.items():
            value = value.replace(before, after)
        path.write_text(value, encoding="utf-8")


def drop_finding(package: Path, finding_id: str, anchor_id: str) -> None:
    """Take a comment out of the active ledgers. The audit rows keep its ID.

    A row that quoted the comment's evidence now points at the paper itself.
    """
    ledger = read(package / "findings.json")
    ledger["findings"] = [row for row in ledger["findings"] if row["id"] != finding_id]
    for rank, row in enumerate(ledger["findings"], start=1):
        row["importance_rank"] = rank
    write(package / "findings.json", ledger)
    active = ledger["findings"]
    run = read(package / "run.json")
    run["counts"] = {
        **{severity: sum(row["severity"] == severity for row in active) for severity in ("critical", "major", "minor", "info")},
        "essential": 0,
    }
    run["finding_granularity"].update(
        unique_defect_count=len(active),
        occurrence_count=sum(len(row["related_locations"]) for row in active),
        evidence_record_count=sum(len(row["evidence"]) for row in active),
    )
    write(package / "run.json", run)
    verification = read(package / "evidence" / "verification.json")
    verification["records"] = [row for row in verification["records"] if row["finding_id"] != finding_id]
    write(package / "evidence" / "verification.json", verification)

    def repoint(node: object) -> None:
        if isinstance(node, dict):
            if node.get("kind") == "finding_evidence" and str(node.get("id")).startswith(f"EVD-{finding_id}-"):
                node.update(kind="anchor", id=anchor_id)
            for value in node.values():
                repoint(value)
        elif isinstance(node, list):
            for value in node:
                repoint(value)

    for name in ("claims", "analytical-audit", "writing"):
        value = read(package / "evidence" / f"{name}.json")
        repoint(value)
        write(package / "evidence" / f"{name}.json", value)


def set_synthesis(package: Path, assessment: str, convincingness: str) -> None:
    synthesis = read(package / "synthesis.json")
    strength = "The model is short, and a reader can check the payoff comparison directly."
    rationale = "No journal was named, so no recommendation is given."
    writing = [row for row in read(package / "findings.json")["findings"] if row["report_channel"] == "writing"]
    synthesis.update(
        overall_assessment=assessment, strengths=[strength], posture_rationale=rationale,
        upgrade_conditions=[], convincingness=convincingness, principal_concerns=[],
        other_major_finding_ids=[], writing_finding_count=len(writing),
    )
    synthesis["support_mappings"] = [
        {
            "target_type": target, "target_id": None, "target_index": index, "statement": statement,
            "claim_ids": ["CLM-01"], "finding_ids": [], "evidence_ids": [],
        }
        for target, index, statement in (
            ("overall_assessment", None, assessment), ("strength", 0, strength),
            ("posture_rationale", None, rationale), ("convincingness", None, convincingness),
        )
    ]
    write(package / "synthesis.json", synthesis)


def adjudicate(package: Path, decisions: dict[str, dict]) -> None:
    value = read(package / LEDGER)
    for record in value["records"]:
        record.update(decisions[record["prior_finding_id"]])
    write(package / LEDGER, value)


def verdict(result: str, anchor_id: str, reason: str, outcome: str, *successors: str) -> dict:
    return {
        "outcome": outcome,
        "successor_finding_ids": list(successors),
        "rationale": reason,
        "checks": [{
            "type": "reread", "result": result, "anchor_ids": [anchor_id], "computation_ids": [],
            "notes": "The sentence was reread in the revised paper.",
        }],
    }


def open_round(package: Path, finished: Path, *, ledgers: Path) -> None:
    """Start a round with the documented command, then add the reviewer's ledgers."""
    result = start(package, finished)
    assert result.returncode == 0, result.stdout + result.stderr
    prior_round = json.loads(result.stdout.split('"prior_round": ', 1)[1])
    for path in ledgers.rglob("*"):
        relative = path.relative_to(ledgers)
        if path.is_file() and relative.as_posix() != LEDGER and "prior-round" not in relative.parts:
            (package / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, package / relative)
    run = read(package / "run.json")
    run["prior_round"] = prior_round
    write(package / "run.json", run)


def build_rounds(root: Path) -> list[Path]:
    """Finalize three rounds and return their folders."""
    first, second, third = (root / name for name in ("review", "review-round-2", "review-round-3"))
    shutil.copytree(EXAMPLES / "full", first / "supporting")
    draft_two, draft_three = root / "draft-2", root / "draft-3"
    result = finalize(first / "supporting")
    assert result.returncode == 0, result.stdout + result.stderr
    decide(first, {
        "WRT-01": ("deferred", "At the final copyedit.", None),
        "LOGIC-01": ("not_addressable", SET_ASIDE, None),
    })
    kept = [contents(first)]

    shutil.copytree(EXAMPLES / "full", draft_two)
    package = second / "supporting"
    open_round(package, first, ledgers=draft_two)
    revise(package, "An agent chooses", "A single agent chooses")
    drop_finding(package, "LOGIC-01", "ANC-01")
    candidates = read(package / "evidence/candidates.json")
    candidates["candidates"][0].update(
        disposition="user_excluded",
        disposition_reason="The sentence is unchanged, and the author set this comment aside.",
    )
    write(package / "evidence/candidates.json", candidates)
    set_synthesis(
        package,
        "The note compares two actions. The author set aside the comment about equal payoffs, and that sentence is unchanged.",
        "The argument holds whenever the two payoffs differ.",
    )
    # The published example is this round's reconciliation.
    adjudicate(package, {
        record["prior_finding_id"]: record
        for record in read(EXAMPLES / "round-reconciliation.json")["records"]
    })
    result = finalize(package)
    assert result.returncode == 0, result.stdout + result.stderr
    decide(second, {"WRT-01": ("ready_for_recheck", "Corrected.", "P2")})
    kept.append(contents(second))

    shutil.copytree(package, draft_three)
    package = third / "supporting"
    open_round(package, second, ledgers=draft_three)
    revise(package, "characterize the", "characterizes the")
    drop_finding(package, "WRT-01", "ANC-02")
    candidates["candidates"] = [row for row in candidates["candidates"] if row["finding_id"] != "WRT-01"]
    write(package / "evidence/candidates.json", candidates)
    coverage = read(package / "evidence/coverage.json")
    for row in coverage["units"] + coverage["dimensions"] + coverage["burden_audits"]:
        row["finding_ids"] = [value for value in row["finding_ids"] if value != "WRT-01"]
        if row["status"] == "findings" and not row["finding_ids"]:
            row["status"] = "checked_no_issue"
    write(package / "evidence/coverage.json", coverage)
    writing = read(package / "evidence/writing.json")
    writing.update(highest_return_finding_ids=[], finding_links=[], assessment_summary="No language error was found.")
    writing["section_audit"][0].update(reader_friction="None.", revision_direction="None needed.", finding_ids=[])
    writing["mechanics"][0].update(
        status="checked_clean_group", finding_ids=[], locator="Complete manuscript", quote=None, correction=None,
        occurrences=[], reader_consequence="No language error interrupts the reader.", priority="not_applicable",
        notes="Every sentence was checked.",
        evidence_refs=[{"kind": "anchor", "id": "ANC-03", "purpose": "checked_absence"}],
    )
    write(package / "evidence/writing.json", writing)
    set_synthesis(
        package,
        "The note compares two actions, and its prose is now clean.",
        "The argument holds whenever the two payoffs differ.",
    )
    adjudicate(package, {"WRT-01": verdict("passed", "ANC-02", "The verb agrees with its subject.", "resolved")})
    result = finalize(package)
    assert result.returncode == 0, result.stdout + result.stderr
    # No round changed the folder of an earlier one.
    assert kept == [contents(first), contents(second)]
    return [first, second, third]


class LaterRoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(tempfile.mkdtemp(prefix="econ-review-rounds-")).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.rounds = build_rounds(cls.root)

    def copy(self, number: int) -> Path:
        temporary = Path(tempfile.mkdtemp(prefix="econ-review-round-copy-")).resolve()
        self.addCleanup(shutil.rmtree, temporary, ignore_errors=True)
        shutil.copytree(self.rounds[number - 1], temporary / "review")
        return temporary / "review" / "supporting"

    def test_every_round_stays_final(self) -> None:
        for review in self.rounds:
            with self.subTest(review.name):
                self.assertEqual(FINALIZER.check(review / "supporting"), [])
                self.assertTrue((review / "paper-review.pdf").is_file())

    def test_the_ledgers_of_round_two_still_record_the_problem(self) -> None:
        evidence = self.rounds[1] / "supporting" / "evidence"
        claims = read(evidence / "claims.json")
        self.assertEqual("scope_expansion", claims["claim_families"][0]["occurrences"][0]["relation_to_canonical"])
        self.assertEqual("partially_convincing", claims["central_argument_assessment"]["status"])
        self.assertIn('"status": "issue"', (evidence / "analytical-audit.json").read_text(encoding="utf-8"))

        candidates = {row["id"]: row for row in read(evidence / "candidates.json")["candidates"]}
        self.assertEqual("user_excluded", candidates["CND-001"]["disposition"])

    def test_the_verdict_names_a_major_comment_that_was_set_aside(self) -> None:
        left_out = "1 major comment that the author set aside"
        for review in self.rounds[1:]:
            for path in (review / "README.md", review / "reports/referee-report.md", review / "supporting/README.md"):
                with self.subTest(review.name, file=path.name):
                    text = path.read_text(encoding="utf-8")
                    self.assertIn(f"Apart from {left_out}, nothing in this review overturns the main claim.", text)
                    self.assertNotIn("Nothing in this review overturns", text)
                    self.assertNotIn("No issue found in this review would prevent publication", text)
            self.assertIn(
                f"Apart from {left_out}, no issue found in this review would prevent publication by itself.",
                (review / "reports/referee-report.md").read_text(encoding="utf-8"),
            )
        self.assertNotIn("set aside", (self.rounds[0] / "README.md").read_text(encoding="utf-8"))

    def test_the_readme_with_a_recommendation_names_it_too(self) -> None:
        for number, shown in ((1, False), (2, True)):
            package = self.copy(number)
            synthesis = read(package / "synthesis.json")
            synthesis["review_posture"] = "strong_r_and_r"
            write(package / "synthesis.json", synthesis)
            text = DELIVERY.delivery_readme(package)
            self.assertIn("Recommendation: Strong R&R.", text)
            left_out = "This review leaves out 1 major comment that the author set aside."
            self.assertEqual(shown, f"**{left_out}**" in text)
            supporting = REPORTS.render_landing_page(
                package, read(package / "findings.json"), synthesis, read(package / "run.json"), True,
            )
            self.assertEqual(shown, f"\n\n{left_out}\n\n**Recommendation:** Strong R&R\n" in supporting)

    def test_the_verdict_with_an_open_concern_says_what_it_leaves_out(self) -> None:
        package = self.rounds[0] / "supporting"
        ledger, synthesis = read(package / "findings.json"), read(package / "synthesis.json")
        # The report says it once: in the verdict, or beside a recommendation under the issues.
        for posture, sentence in (
            ("not_assessed", " This assessment leaves out 1 major comment that the author set aside.\n"),
            ("weak_r_and_r", "\n\nThis section leaves out 1 major comment that the author set aside.\n"),
        ):
            report = REPORTS.render_report(
                ledger, {**synthesis, "review_posture": posture}, set_aside=[{"severity": "major"}],
            )
            self.assertIn(sentence, report)
            self.assertEqual(1, report.count("that the author set aside"))
        plain = " ".join(REPORTS.technical_verdict(ledger, synthesis))
        self.assertEqual(plain, " ".join(REPORTS.technical_verdict(ledger, synthesis, [{"severity": "minor"}])))
        self.assertEqual(
            plain + " This assessment leaves out 2 critical or major comments that the author set aside.",
            " ".join(REPORTS.technical_verdict(ledger, synthesis, [{"severity": "major"}, {"severity": "critical"}])),
        )

    def test_a_reject_can_rest_on_a_comment_that_was_set_aside(self) -> None:
        refusal = "synthesis recommends Reject but names no principal concern as its ground"
        rationale = "The proposition is false when the two payoffs are equal, and the authors will not change it."
        title = "The uniqueness claim fails when the two payoffs are equal"
        for number, cited, accepted in ((2, [], False), (2, ["LOGIC-99"], False), (2, ["LOGIC-01"], True), (3, ["LOGIC-01"], True)):
            with self.subTest(round=number, cited=cited):
                package = self.copy(number)
                run, synthesis = read(package / "run.json"), read(package / "synthesis.json")
                run.update(status="draft", target={"venue": "Journal of Examples", "tier": "leading-field"})
                synthesis.update(review_posture="reject", posture_rationale=rationale)
                next(
                    row for row in synthesis["support_mappings"] if row["target_type"] == "posture_rationale"
                ).update(statement=rationale, finding_ids=cited)
                write(package / "run.json", run)
                write(package / "synthesis.json", synthesis)
                (package / "finalization.json").unlink()
                result = finalize(package)
                output = result.stdout + result.stderr
                self.assertEqual(accepted, result.returncode == 0, output)
                if not accepted:
                    self.assertIn(f"{refusal}; if the ground is a comment that the author set aside, cite it", output)
                    continue
                self.assertEqual(FINALIZER.check(package), [])
                report = (package.parent / "reports/referee-report.md").read_text(encoding="utf-8")
                self.assertIn(
                    f"**Recommendation**: Reject\n\n{rationale}\n\n"
                    f"The recommendation rests on 1 major comment that the author set aside: {title}.\n",
                    report,
                )
                self.assertIn("Apart from 1 major comment that the author set aside, no issue", report)
                for readme in (package / "README.md", package.parent / "README.md"):
                    self.assertIn(
                        "This review leaves out 1 major comment that the author set aside, "
                        "and the recommendation rests on it.",
                        readme.read_text(encoding="utf-8"),
                    )

    def test_a_reject_says_which_of_several_set_aside_comments_it_rests_on(self) -> None:
        ledger = read(self.rounds[0] / "supporting/findings.json")
        rows = [
            {"id": "DATA-01", "severity": "critical", "title": "The sample drops firms that exit"},
            {"finding_id": "DATA-02", "severity": "major", "title": "Is the price index chained?"},
            {"id": "DATA-03", "severity": "minor", "title": "A note is missing"},
        ]

        def opening(posture: str, cited: list[str], concerns: list[dict], claims: tuple = ("CLM-01",)) -> tuple[str, str]:
            synthesis = {"review_posture": posture, "principal_concerns": concerns, "support_mappings": [
                {"target_type": "posture_rationale", "claim_ids": list(claims), "finding_ids": cited},
                {"target_type": "overall_assessment", "finding_ids": ["DATA-01", "DATA-02"]},
            ]}
            return REPORTS.opening_verdict(ledger, synthesis, rows), REPORTS.set_aside_ground(synthesis, rows)

        left_out = "This review leaves out 2 critical or major comments that the author set aside"
        self.assertEqual(opening("weak_r_and_r", ["DATA-01"], []), (f"{left_out}.", ""))
        self.assertEqual(opening("reject", ["DATA-03"], []), (f"{left_out}.", ""))
        # The comment is a ground only beside the claim that it puts in doubt.
        self.assertEqual(opening("reject", ["DATA-01"], [], claims=()), (f"{left_out}.", ""))
        self.assertEqual(opening("reject", ["DATA-01"], [{}]), (
            f"{left_out}, and the recommendation also rests on 1 of them.",
            "The recommendation also rests on 1 critical comment that the author set aside: "
            "The sample drops firms that exit.",
        ))
        self.assertEqual(opening("reject", ["DATA-01", "DATA-02"], []), (
            f"{left_out}, and the recommendation rests on them.",
            "The recommendation rests on 2 critical or major comments that the author set aside: "
            "The sample drops firms that exit; Is the price index chained?",
        ))

    def test_the_progress_report_shows_the_decision_of_the_author(self) -> None:
        second, third = (
            (review / "reports/round-progress.md").read_text(encoding="utf-8") for review in self.rounds[1:]
        )
        for text in (
            "- Set aside by the author as not relevant or not addressable: 1\n",
            "- Put off by the author to a later round: 1 (also counted above)\n",
            "The author put this comment off to a later round.",
            "The author set this comment aside because this revision cannot address it.",
            "This comment stays out of the current review because the author set it aside.",
            "- **Reread.** The proposition was reread",
        ):
            self.assertIn(text, second)
        # The report counts the comments set aside before this round, as its verdict does.
        for review, counted in zip(self.rounds[1:], (
            "1 prior comment set aside by the author. ",
            "0 prior comments set aside by the author in this round and 1 in earlier rounds. ",
        )):
            self.assertIn(counted, (review / "reports/referee-report.md").read_text(encoding="utf-8"))
            self.assertIn(
                "the referee report, prior-round progress, the editing comments, and the revision plan",
                " ".join((review / "README.md").read_text(encoding="utf-8").split()),
            )
        # Nothing was satisfied: one comment is unchanged and the other set aside.
        self.assertNotIn("condition satisfied", second)
        self.assertNotIn("Put off by the author", third)
        self.assertIn("## Comments closed in earlier rounds", third)
        self.assertIn("The uniqueness claim fails when the two payoffs are equal: set aside by the author.", third)

    def test_the_readme_leads_to_the_next_round_or_ends_the_cycle(self) -> None:
        first, second, third = ((review / "README.md").read_text(encoding="utf-8") for review in self.rounds)
        for text in (first, second):
            self.assertIn("as the next round", text)
            self.assertIn("`revision-response.json`", text)
            self.assertNotIn("round 2", text)
            self.assertNotIn("no further round is needed", text)
        self.assertIn("No comments are open, so no further round is needed.", third)
        self.assertNotIn("decide every comment", third)

    def test_a_review_without_open_comments_has_no_empty_sections(self) -> None:
        reports = self.rounds[2] / "reports"
        self.assertIn(
            "## Detailed Comments (0)\n\nThere are no open comments on the substance of the paper.",
            (reports / "referee-report.md").read_text(encoding="utf-8"),
        )
        plan = (reports / "revision-plan.md").read_text(encoding="utf-8")
        self.assertIn("There are no open comments, so no revision is outstanding.", plan)
        self.assertNotIn("Work through", plan)

    def test_a_closed_comment_cannot_return(self) -> None:
        package = self.copy(3)
        original = next(
            row for row in read(self.rounds[0] / "supporting/findings.json")["findings"] if row["id"] == "LOGIC-01"
        )
        ledger = read(package / "findings.json")
        ledger["findings"].append(original)
        reconciliation = read(package / LEDGER)
        self.assertEqual(
            [("LOGIC-01", "user_excluded", "major")],
            [(row["finding_id"], row["outcome"], row["severity"]) for row in reconciliation["closed_findings"]],
        )
        reconciliation["new_finding_ids"] = ["LOGIC-01"]
        write(package / LEDGER, reconciliation)
        errors = RECONCILE.validate_round_reconciliation(package, read(package / "run.json"), ledger)
        self.assertTrue(any("LOGIC-01 was set aside by the author in an earlier round" in error for error in errors), errors)

        reconciliation["closed_findings"][0]["outcome"] = "resolved"
        write(package / LEDGER, reconciliation)
        errors = RECONCILE.validate_round_reconciliation(package, read(package / "run.json"), ledger)
        self.assertTrue(any("if the problem is back, report it under a new ID" in error for error in errors), errors)

        reconciliation["closed_findings"] = []
        write(package / LEDGER, reconciliation)
        errors = RECONCILE.validate_round_reconciliation(package, read(package / "run.json"), ledger)
        self.assertIn("closed_findings omits comments closed in an earlier round: LOGIC-01", errors)

    def test_a_closed_comment_keeps_its_severity_and_title(self) -> None:
        package = self.copy(3)
        reconciliation = read(package / LEDGER)
        # A fourth round carries the row of the third.
        write(package / RECONCILE.PRIOR_RECONCILIATION_JSON, {
            **reconciliation, "records": [],
            "closed_findings": [{**reconciliation["closed_findings"][0], "severity": "minor", "title": "A typo in Table 1"}],
        })
        current = {row["id"] for row in read(package / "findings.json")["findings"]}
        errors = RECONCILE._closed_finding_errors(package, reconciliation, current)
        self.assertEqual(2, len(errors), errors)
        self.assertIn("closed_findings changes the severity of LOGIC-01 from 'minor' to 'major'", errors[0])
        self.assertIn("closed_findings changes the title of LOGIC-01 from 'A typo in Table 1'", errors[1])

    def test_a_comment_repaired_after_it_was_set_aside_can_be_resolved(self) -> None:
        # In the round that follows the decision, and in a later one.
        package = self.copy(2)
        reconciliation = read(package / LEDGER)
        next(row for row in reconciliation["records"] if row["prior_finding_id"] == "LOGIC-01")["outcome"] = "resolved"
        write(package / LEDGER, reconciliation)
        run = read(package / "run.json")
        self.assertEqual([], RECONCILE.validate_round_reconciliation(
            package, run, read(package / "findings.json"), check_markdown=False,
        ))
        self.assertEqual({}, RECONCILE.set_aside_comments(package, run))

        package = self.copy(3)
        reconciliation = read(package / LEDGER)
        reconciliation["closed_findings"][0]["outcome"] = "resolved"
        write(package / LEDGER, reconciliation)
        run = read(package / "run.json")
        errors = RECONCILE.validate_round_reconciliation(
            package, run, read(package / "findings.json"), check_markdown=False,
        )
        self.assertEqual([], errors)
        self.assertEqual({}, RECONCILE.set_aside_comments(package, run))

    def test_only_a_comment_that_was_set_aside_can_be_cited_while_inactive(self) -> None:
        package = self.copy(3)
        for finding_id, accepted in (("LOGIC-01", True), ("WRT-01", False)):
            claims = read(package / "evidence/claims.json")
            claims["claim_families"][0]["finding_ids"] = [finding_id]
            write(package / "evidence/claims.json", claims)
            errors = VALIDATOR.validate_review(package)
            unknown = f"claim family CLM-01 references unknown or inactive finding {finding_id}"
            self.assertEqual(accepted, unknown not in errors, errors)

    def test_exhibits_merged_candidates_and_the_synthesis_can_cite_it_too(self) -> None:
        for finding_id, accepted in (("LOGIC-01", True), ("LOGIC-99", False)):
            package = self.copy(2)
            rows = read(EXAMPLES / "exhibit-rows.json")
            for kind in ("figure", "table"):
                path = package / f"evidence/{kind}s.json"
                write(path, {**read(path), f"{kind}s": [{**rows[f"{kind}_row"], "finding_ids": [finding_id]}]})
            candidates = read(package / "evidence/candidates.json")
            candidates["candidates"].append({
                **candidates["candidates"][0], "id": "CND-099", "finding_id": finding_id,
                "disposition": "merged", "merged_into_candidate_id": "CND-001",
            })
            write(package / "evidence/candidates.json", candidates)
            synthesis = read(package / "synthesis.json")
            synthesis["support_mappings"][0]["finding_ids"] = [finding_id]
            write(package / "synthesis.json", synthesis)
            errors = "\n".join(VALIDATOR.validate_review(package))
            for refusal in (
                f"figure {rows['figure_row']['id']} references unknown or inactive finding {finding_id}",
                f"table {rows['table_row']['id']} references unknown or inactive finding {finding_id}",
                f"retained candidate CND-099 maps to unknown or inactive finding {finding_id}",
                "retained candidates omitted from active findings: CND-099",
                f"synthesis support mapping references unknown findings: {finding_id}",
            ):
                with self.subTest(refusal):
                    self.assertEqual(accepted, refusal not in errors, errors)

    def test_a_candidate_is_excluded_only_by_the_author(self) -> None:
        package = self.copy(1)
        candidates = read(package / "evidence/candidates.json")
        candidates["candidates"][0].update(disposition="user_excluded", disposition_reason="Set aside.")
        write(package / "evidence/candidates.json", candidates)
        errors = VALIDATOR.validate_review(package)
        self.assertIn("candidate CND-001 is user_excluded, but the author did not set aside LOGIC-01", errors)

    def test_prior_round_needs_no_agent_response_entry(self) -> None:
        run = read(self.rounds[1] / "supporting/run.json")
        del run["prior_round"]["agent_response_path"]
        self.assertEqual([], list(ROUND.Draft202012Validator(read(ROUND.RUN_SCHEMA)).iter_errors(run)))
        self.assertEqual([], RECONCILE.validate_round_reconciliation(
            self.rounds[1] / "supporting", run, read(self.rounds[1] / "supporting/findings.json"),
        ))

    def test_finalizing_over_the_earlier_round_stops_before_any_change(self) -> None:
        for kept, named in (("*.json", "revision-tasks.json"), ("*.pdf", "paper-review.pdf")):
            with self.subTest(named):
                package = self.copy(1)
                review = package.parent
                receipt = (package / "finalization.json").read_bytes()
                shutil.rmtree(package)
                shutil.copytree(self.rounds[1] / "supporting", package)
                (package / "finalization.json").write_bytes(receipt)
                for path in review.iterdir():
                    if path.is_file() and not path.match(kept):
                        path.unlink()
                before = contents(review)
                result = finalize(package)
                self.assertNotEqual(0, result.returncode)
                self.assertIn("still holds files of the earlier round", result.stderr)
                self.assertIn(named, result.stderr)
                self.assertEqual(before, contents(review))

    def test_a_round_starts_only_in_a_new_folder_from_finished_decisions(self) -> None:
        review = self.copy(1).parent
        before = contents(review)
        for target in (review / "supporting", review / "round-2/supporting", review):
            result = start(target, review)
            self.assertEqual(1, result.returncode)
            self.assertIn("give the next round a new folder", result.stderr)
        second = review.parent / "review-round-2/supporting"
        self.assertEqual(0, start(second, review).returncode)
        self.assertEqual(before, contents(review))
        self.assertIn("already holds a round", start(second, review).stderr)

        third = review.parent / "review-round-3/supporting"
        plan = read(review / "revision-tasks.json")
        plan["tasks"], plan["handoff_ready"] = [], False
        write(review / "revision-tasks.json", plan)
        self.assertIn("the saved decisions do not fit the finished review", start(third, review).stderr)
        (review / "revision-tasks.json").unlink()
        self.assertIn("has no revision-tasks.json", start(third, review).stderr)
        self.assertFalse(third.exists())

    def test_a_round_does_not_start_from_decisions_that_finalizing_would_refuse(self) -> None:
        review = self.copy(1).parent
        path = review / "example-full-001-review-actions.json"
        actions = read(path)
        actions["entries"].append(ROUND.action_entry("FIG-02", "deferred", "Later.", None, 9))
        write(path, actions)
        second = review.parent / "review-round-2/supporting"
        self.assertIn("does not contain (FIG-02)", start(second, review).stderr)
        write(review / "example-full-001-review-actions (1).json", actions)
        self.assertIn("ask the author to keep only the latest", start(second, review).stderr)
        self.assertFalse(second.exists())

    def test_a_response_saved_under_the_name_of_the_template_is_not_lost(self) -> None:
        review = self.copy(1).parent
        plan = read(review / "revision-tasks.json")
        response = {
            "schema_version": "0.1", "kind": "econ-review-agent-response",
            **{field: plan[field] for field in ("plan_id", "source_review_id", "source_review_fingerprint")},
            "responded_at": "2026-07-13T14:00:00Z", "entries": [],
        }
        # An agent on Windows may also save it with other line endings.
        (review / "revision-response.template.json").write_bytes(
            json.dumps(response, indent=2).replace("\n", "\r\n").encode("utf-8")
        )
        second = review.parent / "review-round-2/supporting"
        result = start(second, review)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn(b"\r", (second / "evidence/prior-round/revision-response.json").read_bytes())
        self.assertIn('"agent_response_path": "evidence/prior-round/revision-response.json"', result.stdout)
        self.assertEqual(response, read(second / "evidence/prior-round/revision-response.json"))

    def test_the_written_procedure_works_as_written(self) -> None:
        text = (ROOT / "econ-review/references/revision-cycle.md").read_text(encoding="utf-8")
        root = self.copy(1).parent.parent
        review = root / "review"
        plan = read(review / "revision-tasks.json")
        response = {
            "schema_version": "0.1", "kind": "econ-review-agent-response", "plan_id": plan["plan_id"],
            "source_review_id": plan["source_review_id"],
            "source_review_fingerprint": plan["source_review_fingerprint"], "responded_at": None, "entries": [],
        }
        write(review / "revision-response.template.json", response)
        write(review / "revision-response.json", {**response, "responded_at": "2026-07-13T14:00:00Z"})
        environment = {**os.environ, "REVIEW_PYTHON": sys.executable, "SKILL_ROOT": str(ROOT / "econ-review")}
        commands = [line.strip() for line in text.splitlines() if line.strip().startswith('"$REVIEW_PYTHON"')]
        self.assertEqual(5, len(commands))
        for command in commands[:4]:
            with self.subTest(command):
                result = subprocess.run(
                    ["/bin/sh", "-c", command.replace("<review-id>", "example-full-001")],
                    cwd=root, env=environment, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        printed = json.loads(result.stdout.split('"prior_round": ', 1)[1])
        written = json.loads("{" + re.search(r'"prior_round": \{.*?\}', text, re.DOTALL).group() + "}")["prior_round"]
        self.assertIn(printed.pop("agent_response_path"), text)
        self.assertIsNone(written.pop("agent_response_path"))
        self.assertEqual(printed, written)

    def test_an_editing_comment_can_be_set_aside_while_a_major_one_waits(self) -> None:
        first = self.copy(1).parent
        decide(first, {
            "LOGIC-01": ("deferred", "In the next version.", None),
            "WRT-01": ("not_relevant", "This is our house style.", None),
        })
        package = first.parent / "review-round-2/supporting"
        open_round(package, first, ledgers=EXAMPLES / "full")
        drop_finding(package, "WRT-01", "ANC-02")
        candidates = read(package / "evidence/candidates.json")
        for row in candidates["candidates"]:
            if row["finding_id"] == "WRT-01":
                row.update(disposition="user_excluded", disposition_reason="The author set this comment aside.")
        write(package / "evidence/candidates.json", candidates)
        writing = read(package / "evidence/writing.json")
        writing.update(highest_return_finding_ids=[], finding_links=[])
        write(package / "evidence/writing.json", writing)
        synthesis = read(package / "synthesis.json")
        synthesis["writing_finding_count"] = 0
        write(package / "synthesis.json", synthesis)
        adjudicate(package, {
            "LOGIC-01": verdict("failed", "ANC-01", "The claim is unchanged.", "unchanged", "LOGIC-01"),
            "WRT-01": verdict("passed", "ANC-02", "The same sentence and the same concern.", "user_excluded"),
        })
        result = finalize(package)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual(["WRT-01"], read(package / "evidence/writing.json")["mechanics"][0]["finding_ids"])
        editing = (package.parent / "reports/editing-comments.md").read_text(encoding="utf-8")
        self.assertIn("Apart from corrections that the author set aside, no correction to grammar", editing)
        self.assertNotIn("Replace “characterize”", editing)
        # Only critical and major comments change the verdict.
        self.assertNotIn("set aside", (package.parent / "README.md").read_text(encoding="utf-8"))

    def test_the_literature_section_drops_a_request_that_was_set_aside(self) -> None:
        for review, shown in ((self.rounds[0], True), (self.rounds[1], False)):
            report = (review / "reports/referee-report.md").read_text(encoding="utf-8")
            self.assertEqual(shown, "**Suggested revision:** Cite Example (2025)" in report)
            self.assertIn("Ties in Static Choice", report)
        # An adjacent study is in the report only because of the request.
        external = read(self.rounds[0] / "supporting/evidence/external-sources.json")
        external["frontier_audit"]["candidate_screening"][0].update(
            materiality="adjacent", disposition="material_adjacent", recommended_actions=["add_citation"],
        )
        for set_aside, shown in (([], True), (["LOGIC-01"], False)):
            with self.subTest(set_aside=set_aside):
                lines = REPORTS.contribution_comparison_lines(RECONCILE.printed_literature(external, set_aside))
                self.assertIs(shown, "Ties in Static Choice" in "\n".join(lines))

    def test_a_literature_claim_shared_with_an_open_comment_is_noted(self) -> None:
        package = self.copy(2)
        path = package / "evidence/external-sources.json"
        external = read(path)
        claim = external["frontier_audit"]["claim_assessments"][0]
        self.assertEqual(["LOGIC-01"], claim["finding_ids"])
        for cited, noted in ((["LOGIC-01"], 0), (["LOGIC-01", "WRT-01"], 1), (["WRT-01"], 0)):
            with self.subTest(cited=cited):
                claim["finding_ids"] = cited
                write(path, external)
                notes = [note for note in FINALIZER.wording_notes(package) if "literature claim" in note]
                self.assertEqual(noted, len(notes), notes)
                self.assertTrue(all("names LOGIC-01, which the author set aside" in note for note in notes))


if __name__ == "__main__":
    unittest.main()
