#!/usr/bin/env python3
"""Regression tests for the canonical revision-plan generator."""

from __future__ import annotations

import importlib.util
import copy
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "generate_fix_plan.py"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
SPEC = importlib.util.spec_from_file_location("generate_fix_plan", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
from generate_reports import constructive_feedback  # noqa: E402


class GenerateFixPlanTests(unittest.TestCase):
    def test_each_finding_id_appears_once_in_a_hidden_link(self) -> None:
        output = MODULE.render(FIXTURE)
        finding_ids = re.findall(r"^<!-- finding_id: ([A-Z][A-Z0-9_-]*-[0-9]{2,}) -->$", output, re.MULTILINE)
        self.assertTrue(finding_ids)
        for finding_id in finding_ids:
            self.assertEqual(
                re.findall(rf"\b{re.escape(finding_id)}\b", output),
                [finding_id],
            )
            self.assertNotRegex(
                output,
                re.compile(rf"^### .*{re.escape(finding_id)}", re.MULTILINE),
            )
        labels = re.findall(r"^### ((?:Editing c|C)omment [0-9]+):", output, re.MULTILINE)
        self.assertEqual(len(labels), len(finding_ids))
        self.assertEqual(len(set(labels)), len(labels))

    def test_plan_reuses_the_report_and_editing_comment_numbers(self) -> None:
        output = MODULE.render(FIXTURE)
        report = (FIXTURE / "report.md").read_text(encoding="utf-8")
        editing = (FIXTURE / "editing-comments.md").read_text(encoding="utf-8")

        def numbered(markdown: str) -> dict[str, str]:
            return {
                finding_id: number
                for number, finding_id in re.findall(
                    r"^### ([0-9]+)\. [^\n]*\n<!-- finding_id: ([A-Z][A-Z0-9_-]*-[0-9]{2,}) -->$",
                    markdown,
                    re.MULTILINE,
                )
            }

        expected = {key: f"Comment {value}" for key, value in numbered(report).items()}
        expected.update({key: f"Editing comment {value}" for key, value in numbered(editing).items()})
        plan = dict(
            (finding_id, label)
            for label, finding_id in re.findall(
                r"^### ((?:Editing c|C)omment [0-9]+): [^\n]*\n<!-- finding_id: ([A-Z][A-Z0-9_-]*-[0-9]{2,}) -->$",
                output,
                re.MULTILINE,
            )
        )
        self.assertTrue(plan)
        self.assertEqual(plan, expected)
        self.assertIn("Editing comment 1:", output)
        self.assertIn("so each number names the same issue in every document", output)

    def test_objective_names_the_target_tier_in_prose(self) -> None:
        self.assertEqual(MODULE.target_label({"venue": None, "tier": "leading-field"}), "a leading field journal")
        self.assertEqual(MODULE.target_label({"venue": None, "tier": "top-general"}), "a top general-interest journal")
        self.assertEqual(MODULE.target_label({"venue": None, "tier": "unspecified"}), "the intended audience")
        self.assertEqual(MODULE.target_label({"venue": "Journal of Urban Economics", "tier": "leading-field"}), "Journal of Urban Economics")
        for tier in ("top-general", "leading-field", "standard-field", "regional-specialized"):
            self.assertNotEqual(MODULE.target_label({"venue": None, "tier": tier}), tier)
            self.assertTrue(MODULE.target_label({"venue": None, "tier": tier}).startswith("a "))

    def test_prerequisites_come_first_and_the_rest_keep_importance_order(self) -> None:
        base = copy.deepcopy(MODULE.load(FIXTURE / "findings.json")["findings"][0])
        rows = []
        for finding_id, severity, rank, dependencies in (
            ("MAJOR-01", "major", 1, ["MAJOR-03"]),
            ("MAJOR-02", "major", 2, []),
            ("MAJOR-03", "major", 3, []),
            ("MINOR-01", "minor", 4, []),
        ):
            row = copy.deepcopy(base)
            row.update({"id": finding_id, "severity": severity, "decision_role": "revision_value", "importance_rank": rank})
            row["fix"]["dependencies"] = dependencies
            rows.append(row)
        # The old wave order listed every dependency-free item (including the
        # minor one) before MAJOR-01.
        self.assertEqual(
            [row["id"] for row in MODULE.dependency_order(rows)],
            ["MAJOR-02", "MAJOR-03", "MAJOR-01", "MINOR-01"],
        )

    def test_actions_are_checkable_and_completion_language_is_explained(self) -> None:
        output = MODULE.render(FIXTURE)
        headings = re.findall(r"^### (?:Editing c|C)omment [0-9]+:", output, re.MULTILINE)
        checkboxes = re.findall(r"^- \[ \] \*\*Action:\*\*", output, re.MULTILINE)
        self.assertEqual(len(checkboxes), len(headings))
        self.assertIn("Work through P0, then P2, in the order listed.", output)
        self.assertIn("A later review confirms whether each revision resolves the concern", output)
        self.assertNotIn("**Feasibility:**", output)
        self.assertNotIn("Audit trail", output)
        self.assertNotIn("review-actions.json", output)
        self.assertNotIn("Review Desk", output)
        self.assertNotIn("**Ready for recheck**", output)

    def test_dependency_order_is_severity_first_then_decision_role(self) -> None:
        base = copy.deepcopy(MODULE.load(FIXTURE / "findings.json")["findings"][0])
        rows = []
        for finding_id, severity, role, rank in (
            ("MINOR-01", "minor", "potentially_dispositive", 1),
            ("CRIT-01", "critical", "potentially_dispositive", 99),
            ("MAJOR-02", "major", "revision_value", 2),
            ("MAJOR-01", "major", "potentially_dispositive", 50),
        ):
            row = copy.deepcopy(base)
            row.update({
                "id": finding_id,
                "severity": severity,
                "decision_role": role,
                "importance_rank": rank,
            })
            row["fix"]["dependencies"] = []
            rows.append(row)
        self.assertEqual(
            [row["id"] for row in MODULE.dependency_order(rows)],
            ["CRIT-01", "MAJOR-01", "MAJOR-02", "MINOR-01"],
        )
        self.assertEqual(MODULE.bucket(rows[1]), "P0")

    def test_render_rejects_critical_finding_without_p0_classification(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "review"
            shutil.copytree(FIXTURE, target)
            ledger_path = target / "findings.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            row = ledger["findings"][0]
            row.update({"severity": "critical", "decision_role": "revision_value", "essential": False})
            ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "critical.*potentially_dispositive.*essential.*P0"):
                MODULE.render(target)

    def test_canonical_resolution_and_payoff_render_without_reconstruction(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        first = ledger["findings"][0]
        output = MODULE.render(FIXTURE)
        self.assertIn(f"- **Payoff:** {first['fix']['publishability']}", output)
        expected_closure = MODULE.without_self_reference(first["fix"]["resolved_when"], first["id"])
        self.assertIn(f"- **Done when:** {expected_closure}", output)

    def test_action_gives_the_first_repair_and_leaves_the_rest_to_the_comment(self) -> None:
        for what, how, expected in (
            ("State a tie-breaking rule.", "Revise Proposition 1 and its proof.", "State a tie-breaking rule."),
            # A step that contains the first repair takes its place, as it does in the report.
            ("Revise Proposition 1.", "Revise Proposition 1 and its proof.", "Revise Proposition 1 and its proof."),
            ("Report the clustering level.", "Report the clustering level.", "Report the clustering level."),
            ("", "Cluster by state.", "Cluster by state."),
            # "Table 1" is not contained in "Table 10".
            ("Correct Table 1.", "Correct Table 10.", "Correct Table 1."),
        ):
            with self.subTest(what=what, how=how):
                fix = {"what": what, "how": how}
                self.assertEqual(MODULE.combined_action(fix, "SE-01", None), expected)
        with self.assertRaisesRegex(ValueError, "SE-01"):
            MODULE.combined_action({"what": " ", "how": None}, "SE-01")

    def test_every_step_is_in_the_plan_or_in_the_comment(self) -> None:
        def change(row: dict) -> None:
            row["minimum_repair"] = "Report both estimates. Correct Table 1."
            row["fix"]["how"] = "Correct Table 1 and its note. Cluster by state. Then discuss the gap."

        item, top = self.plan_item("LOGIC-01", change)
        self.assertIn("- [ ] **Action:** Report both estimates. Correct Table 1 and its note.\n", item)
        self.assertIn("the comment gives the evidence, the reasons, and every step.", top)
        ledger = MODULE.load(FIXTURE / "findings.json")
        row = next(item for item in ledger["findings"] if item["id"] == "LOGIC-01")
        change(row)
        self.assertEqual(
            constructive_feedback(row),
            "Report both estimates. Correct Table 1 and its note. Cluster by state. Then discuss the gap.",
        )

    def plan_item(self, finding_id: str, change) -> tuple[str, str]:
        """Render the fixture after *change*; return the item and the text before the items."""
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "review"
            shutil.copytree(FIXTURE, target)
            ledger = json.loads((target / "findings.json").read_text(encoding="utf-8"))
            change(next(row for row in ledger["findings"] if row["id"] == finding_id))
            (target / "findings.json").write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
            output = MODULE.render(target)
        item = output.split(f"<!-- finding_id: {finding_id} -->", 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
        return item, output.split("\n## P0", 1)[0]

    def test_action_starts_with_the_minimum_repair(self) -> None:
        def change(row: dict) -> None:
            row["minimum_repair"] = "Run the shock under both rules, or drop the claim about the rule."
            row["fix"].update(
                what="Separate the two policies.",
                how="Hold purchases fixed. The first option supports the claim; the second needs only new wording.",
            )

        item, _ = self.plan_item("LOGIC-01", change)
        self.assertIn(
            "- [ ] **Action:** Run the shock under both rules, or drop the claim about the rule.\n", item,
        )
        # Older ledgers have no minimum repair.
        self.assertEqual(MODULE.combined_action({"what": "Report the size.", "how": ""}, "NUM-01", None), "Report the size.")

    def test_plan_says_where_to_work_and_leaves_out_an_unusable_label(self) -> None:
        def change(row: dict) -> None:
            row["evidence"][0]["locator"] = {"section": "3", "exhibit": "Table 2", "page": 4}
            row["related_locations"] = ["Section 5, p. 9: conclusion", "SRC-01; block_id=PDF-B0012", "Section 5, p. 9: conclusion"]

        item, _ = self.plan_item("LOGIC-01", change)
        self.assertIn("- **Where:** Section 3, Table 2, PDF p. 4; Section 5, p. 9: conclusion\n", item)
        # The inventory of places normally names the displayed one itself.
        item, _ = self.plan_item("LOGIC-01", lambda row: row.update(related_locations=["Section 3, proof", "Abstract"]))
        self.assertIn("- **Where:** Section 3, proof; Abstract\n", item)
        # "Table 1" is not named by "Table 10", nor "Section 3" by "Section 3.2".
        for locator, places, expected in (
            # The section comes from the anchor of the evidence.
            ({"exhibit": "Table 1"}, ["Table 10, p. 9"], "Section 3, Table 1; Table 10, p. 9"),
            ({"section": "3"}, ["Section 3.2, proof"], "Section 3; Section 3.2, proof"),
        ):
            item, _ = self.plan_item("LOGIC-01", lambda row: (
                row["evidence"][0].update(locator=locator), row.update(related_locations=places),
            ))
            self.assertIn(f"- **Where:** {expected}\n", item)

    def test_plan_gives_exact_wording_only_where_it_is_not_given_already(self) -> None:
        patch = {"before": "The action is unique.", "after": "The action is unique away from\nthe boundary."}
        line = "- **Replace:** “The action is unique.” with “The action is unique away from the boundary.”"
        item, _ = self.plan_item("LOGIC-01", lambda row: row["fix"].update(patch=patch))
        self.assertIn(line, item)
        for finding_id, change in (
            ("LOGIC-01", lambda row: row["fix"].update(patch=None)),
            ("LOGIC-01", lambda row: (
                row.update(minimum_repair="Write: The action is unique away from the boundary."), row["fix"].update(patch=patch),
            )),
            # The copyedit inventory lists this replacement.
            ("WRT-01", lambda row: row["fix"].update(patch=patch)),
        ):
            item, _ = self.plan_item(finding_id, change)
            self.assertNotIn("**Replace:**", item)
        # A short replacement also occurs in actions that do not give it.
        self.assertEqual(
            MODULE.replacement_text({"patch": {"before": "teh", "after": "the"}}, "Correct the typo in the abstract."),
            "“teh” with “the”",
        )
        self.assertEqual(
            MODULE.replacement_text({"patch": {"before": "0.5", "after": "5"}}, "Change the elasticity 0.5 to 0.05."),
            "“0.5” with “5”",
        )
        for action in ("Change 34 percent to 3.4 percent.", "Write “3.4 percent” in the abstract."):
            self.assertEqual(
                MODULE.replacement_text({"patch": {"before": "34 percent", "after": "3.4 percent"}}, action), "",
            )

    def test_plan_reads_chinese_text(self) -> None:
        self.assertEqual(MODULE.without_self_reference("先解决LOGIC-01再修改", "LOGIC-01"), "先解决this finding再修改")
        patch = {"before": "均衡行动是\n唯一的。", "after": "均衡行动在边界处不唯一。"}
        self.assertEqual(
            MODULE.replacement_text({"patch": patch}, "Limit the claim."), "“均衡行动是唯一的。” with “均衡行动在边界处不唯一。”",
        )
        # The action gives the new wording already, without quotation marks.
        self.assertEqual(MODULE.replacement_text({"patch": patch}, "Write: 均衡行动在边界处不唯一。"), "")

    def test_plan_warns_that_replacement_wording_may_not_fit_the_result(self) -> None:
        patch = {"before": "The action is unique.", "after": "The action is unique away from the boundary."}
        warning = "Use such wording only if it is still right once the repairs are done."
        for value, printed in ((patch, True), (None, False)):
            def change(row: dict) -> None:
                row["fix"].update(patch=value)

            with tempfile.TemporaryDirectory() as temporary:
                target = Path(temporary) / "review"
                shutil.copytree(FIXTURE, target)
                ledger = json.loads((target / "findings.json").read_text(encoding="utf-8"))
                for row in ledger["findings"]:
                    change(row)
                (target / "findings.json").write_text(json.dumps(ledger), encoding="utf-8")
                self.assertEqual(warning in MODULE.render(target), printed)

    def test_plan_prints_the_narrower_claim_only_where_it_is_the_repair(self) -> None:
        claim = "Describe the joint effect."
        patch = {"before": "The rule lowers debt.", "after": "The rule and the purchases together lower debt."}
        for repairability, strategy, change, printed in (
            ("claim_narrowing", "clarify_or_disclose", {"patch": None}, True),
            ("within_current_design", "narrow_claim", {"patch": None}, True),
            # Beside another repair, the sentence describes results that may still change.
            ("within_current_design", "correct_error", {"patch": None}, False),
            ("additional_analysis", "add_analysis", {"patch": None}, False),
            # The item gives it already, if in other words.
            ("claim_narrowing", "narrow_claim", {"patch": patch}, False),
            ("claim_narrowing", "narrow_claim", {"what": claim, "patch": None}, False),
        ):
            def update(row: dict) -> None:
                row.update(repairability=repairability)
                row.update({"minimum_repair": change["what"]} if "what" in change else {})
                row["fix"].update(strategy=strategy, claim_narrowing_alternative=claim, **change)

            with self.subTest(repairability=repairability, strategy=strategy, change=change):
                item, top = self.plan_item("LOGIC-01", update)
                self.assertIs(f"- **Narrower claim:** {claim}\n" in item, printed)
                self.assertIs("**Narrower claim** line" in top, printed)
                # It may describe a result that another comment still changes.
                self.assertIs("still right once the repairs are done" in top, printed or bool(change["patch"]))

    def test_plan_says_what_the_full_repair_needs(self) -> None:
        data, design = "The full repair needs new data.", "The present design cannot support the full repair."
        for repairability, supported, new_data, feasibility in (
            ("additional_analysis", True, False, None),
            ("claim_narrowing", False, True, data),
            ("new_evidence", False, True, f"{data} Without them, narrow the claim."),
            ("claim_narrowing", False, False, design),
            ("redesign", False, False, f"{design} Change the design or narrow the claim."),
        ):
            with self.subTest(repairability=repairability, supported=supported, new_data=new_data):
                item, top = self.plan_item("LOGIC-01", lambda row: (
                    row.update(repairability=repairability), row["fix"].update(
                        claim_narrowing_alternative="Describe the joint effect.", requires_new_data=new_data,
                        current_design_can_support_primary_fix=supported,
                    ),
                ))
                self.assertIs("Unless an item says otherwise" in top, feasibility is not None)
                if feasibility:
                    self.assertIn(f"- **Feasibility:** {feasibility}\n", item)
                else:
                    self.assertNotIn("**Feasibility:**", item)

    def test_plan_leaves_out_empty_lines_and_absent_priority_levels(self) -> None:
        item, top = self.plan_item("LOGIC-01", lambda row: row["fix"].update(dependencies=[], effort=None))
        self.assertNotIn("**Dependencies:**", item)
        self.assertNotIn("**Effort:**", item)
        self.assertNotIn("None", item)
        item, _ = self.plan_item("LOGIC-01", lambda row: row["fix"].update(effort="new-data"))
        self.assertIn("- **Effort:** new data\n", item)
        self.assertNotIn("P1", top)
        item, _ = self.plan_item("WRT-01", lambda row: row["fix"].update(dependencies=["LOGIC-01"]))
        self.assertIn("- **Dependencies:** Comment 1\n", item)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "review"
            shutil.copytree(FIXTURE, target)
            ledger = json.loads((target / "findings.json").read_text(encoding="utf-8"))
            ledger["findings"] = [row for row in ledger["findings"] if row["id"] == "LOGIC-01"]
            (target / "findings.json").write_text(json.dumps(ledger), encoding="utf-8")
            # One item needs no order.
            self.assertIn(
                "## How to use this plan\n\nA later review confirms whether each revision", MODULE.render(target),
            )

    def test_plan_names_the_comments_to_settle_before_a_number_is_reworded(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "review"
            shutil.copytree(FIXTURE, target)
            ledger = json.loads((target / "findings.json").read_text(encoding="utf-8"))
            first = next(row for row in ledger["findings"] if row["id"] == "LOGIC-01")
            first.update(severity="major", decision_role="posture_material", repairability="claim_narrowing")
            first["fix"].update(strategy="narrow_claim", effort="minutes", dependencies=[])
            later = copy.deepcopy(first)
            later.update(id="LOGIC-02", title="A second point", importance_rank=2, repairability="additional_analysis")
            later["fix"].update(resolved_when="The new run is reported.", publishability="Settles the second point.")
            ledger["findings"].append(later)
            (target / "findings.json").write_text(json.dumps(ledger), encoding="utf-8")
            output = MODULE.render(target)
        # Importance decides the order, so the wording of Comment 1 comes first in the list.
        self.assertLess(output.index("### Comment 1:"), output.index("### Comment 2:"))
        # So one sentence gives the order and the exception to it.
        self.assertIn(
            "Work through P1, then P2, in the order listed, but leave changes that only reword a number or a claim "
            "until you have settled Comment 2, because that work can change the results. ",
            output.split("\n## P1", 1)[0],
        )
        self.assertNotIn("Before you reword", output)
        self.assertIn("Work through P0, then P2, in the order listed. ", MODULE.render(FIXTURE))

    def test_plan_does_not_move_a_quick_major_fix_to_the_front(self) -> None:
        item, top = self.plan_item("LOGIC-01", lambda row: (
            row.update(severity="major", repairability="within_current_design"),
            row["fix"].update(effort="minutes", dependencies=[]),
        ))
        self.assertIn("- **Effort:** minutes\n", item)
        for text in ("quick", "depends on nothing else", "corrected first"):
            self.assertNotIn(text, top)

    def test_migration_boilerplate_is_rejected(self) -> None:
        row = copy.deepcopy(MODULE.load(FIXTURE / "findings.json")["findings"][0])
        row["fix"]["resolved_when"] = f"{row['id']} closes when a change is visible."
        with self.assertRaisesRegex(ValueError, "observable completion evidence"):
            MODULE.reject_generic_plan_text(row)
        row["fix"]["resolved_when"] = "The revision reports the boundary case."
        row["fix"]["publishability"] = f"Closing {row['id']} removes the submission risk."
        with self.assertRaisesRegex(ValueError, "paper-specific benefit"):
            MODULE.reject_generic_plan_text(row)
        row["fix"]["publishability"] = "Clarifies the boundary of the proposition."
        row["fix"]["resolved_when"] = "The revised paper implements this repair in the cited text or exhibit."
        with self.assertRaisesRegex(ValueError, "paper-specific state"):
            MODULE.reject_generic_plan_text(row)


if __name__ == "__main__":
    unittest.main()
