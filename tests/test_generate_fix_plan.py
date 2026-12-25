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
        self.assertIn("Work from P0 to P2", output)
        self.assertIn("A later review confirms whether each revision resolves the concern", output)
        self.assertIn("Unless an item says otherwise, the current design can support", output)
        self.assertNotIn("- **Feasibility:** The current design can support", output)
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

    def test_action_combines_distinct_direction_and_steps_without_duplication(self) -> None:
        action = MODULE.combined_action({
            "what": "State a tie-breaking rule or weaken uniqueness at equality.",
            "how": "Revise Proposition 1 and its proof.",
        }, "LOGIC-01")
        self.assertEqual(
            action,
            "State a tie-breaking rule or weaken uniqueness at equality. Revise Proposition 1 and its proof.",
        )
        self.assertEqual(MODULE.combined_action({
            "what": "Revise Proposition 1.",
            "how": "Revise Proposition 1 and its proof.",
        }, "LOGIC-01"), "Revise Proposition 1 and its proof.")

    def test_action_keeps_the_full_implementation_steps(self) -> None:
        # The plan is acted on, so a field is left out only when the other says all of it.
        fix = {
            "what": "Change 34 percent to 3.4 percent and audit every headline magnitude for decimal consistency.",
            "how": "Replace 34 percent with 3.4 percent and synchronize the abstract.",
        }
        self.assertEqual(MODULE.combined_action(fix, "NUM-01"), f"{fix['what']} {fix['how']}")
        self.assertEqual(
            MODULE.combined_action({"what": "Report the clustering level.", "how": "Cluster by state."}, "SE-01"),
            "Report the clustering level. Cluster by state.",
        )
        # "Table 1" is not contained in "Table 10".
        for what, how in (("Correct Table 1.", "Correct Table 10."), ("Correct Table 10.", "Correct Table 1.")):
            self.assertEqual(MODULE.combined_action({"what": what, "how": how}, "TAB-01"), f"{what} {how}")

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
            "- [ ] **Action:** Run the shock under both rules, or drop the claim about the rule. "
            "Hold purchases fixed. The first option supports the claim; the second needs only new wording.\n",
            item,
        )
        # Older ledgers have no minimum repair.
        self.assertEqual(MODULE.combined_action({"what": "Report the size.", "how": ""}, "NUM-01", None), "Report the size.")

    def test_plan_says_where_to_work_and_leaves_out_an_unusable_label(self) -> None:
        def change(row: dict) -> None:
            row["evidence"][0]["locator"] = {"section": "3", "exhibit": "Table 2", "page": 4}
            row["related_locations"] = ["Section 5, p. 9: conclusion", "SRC-01; block_id=PDF-B0012", "Section 5, p. 9: conclusion"]

        item, _ = self.plan_item("LOGIC-01", change)
        self.assertIn("- **Where:** Section 3, Table 2, p. 4; Section 5, p. 9: conclusion\n", item)
        # The inventory of places normally names the displayed one itself.
        item, _ = self.plan_item("LOGIC-01", lambda row: row.update(related_locations=["Section 3, proof", "Abstract"]))
        self.assertIn("- **Where:** Section 3, proof; Abstract\n", item)
        # "Table 1" is not named by "Table 10", nor "Section 3" by "Section 3.2".
        for locator, places, expected in (
            ({"exhibit": "Table 1"}, ["Table 10, p. 9"], "Table 1; Table 10, p. 9"),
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
            ("LOGIC-01", lambda row: row["fix"].update(patch=patch, how="Write: The action is unique away from the boundary.")),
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

    def test_plan_warns_that_replacement_wording_may_not_fit_the_result(self) -> None:
        patch = {"before": "The action is unique.", "after": "The action is unique away from the boundary."}
        warning = "use it only if it is still right once the action is done"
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

    def test_plan_says_when_a_claim_has_to_be_narrowed(self) -> None:
        def change(repairability: str, alternative: str | None, supported: bool = True):
            return lambda row: (
                row.update(repairability=repairability),
                row["fix"].update(
                    claim_narrowing_alternative=alternative, current_design_can_support_primary_fix=supported,
                ),
            )

        for arguments, expected in (
            (("claim_narrowing", None), "- **Claim:** This repair narrows the claim.\n"),
            (("claim_narrowing", "The result holds in one factory."),
             "- **Claim:** This repair narrows the claim, for example: The result holds in one factory.\n"),
            (("additional_analysis", "Describe the joint effect."),
             "- **Claim:** Without this repair, the claim has to be narrowed, for example: Describe the joint effect.\n"),
            (("within_current_design", None), None),
            # Feasibility already names the alternative.
            (("redesign", "Describe the joint effect.", False), None),
        ):
            with self.subTest(arguments=arguments):
                item, _ = self.plan_item("LOGIC-01", change(*arguments))
                if expected:
                    self.assertIn(expected, item)
                else:
                    self.assertNotIn("**Claim:**", item)
        self.assertIn("A bounded alternative is: Describe the joint effect.", item)

    def test_quick_major_fixes_come_first(self) -> None:
        def change(**values):
            return lambda row: (
                row.update({key: value for key, value in values.items() if key in {"severity", "repairability"}}),
                row["fix"].update({key: value for key, value in values.items() if key in {"effort", "dependencies"}}),
            )

        quick = {"severity": "critical", "repairability": "within_current_design", "effort": "minutes", "dependencies": []}
        title = MODULE.load(FIXTURE / "findings.json")["findings"][0]["title"]
        _, top = self.plan_item("LOGIC-01", change(**quick))
        self.assertIn(
            "This major point is quick to fix and depends on nothing else, so it can be corrected first:"
            f"\n\n- Comment 1: {title}\n", top,
        )
        for other in ({"effort": "days"}, {"dependencies": ["WRT-01"]}, {"repairability": "additional_analysis"}):
            with self.subTest(other=other):
                ledger = MODULE.load(FIXTURE / "findings.json")
                change(**{**quick, **other})(ledger["findings"][0])
                self.assertEqual(MODULE.quick_major_rows(ledger), [])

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
