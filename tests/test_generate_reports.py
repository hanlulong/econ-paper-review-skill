#!/usr/bin/env python3
"""Regression tests for deterministic current and legacy report generation."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "generate_reports.py"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
SPEC = importlib.util.spec_from_file_location("generate_reports", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class GenerateReportsTests(unittest.TestCase):
    def test_public_fixture_is_canonical(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        run = MODULE.load(FIXTURE / "run.json")
        self.assertEqual(
            MODULE.render_report(ledger, synthesis, run=run), (FIXTURE / "report.md").read_text(encoding="utf-8"),
        )
        self.assertEqual(MODULE.render_writing_report(FIXTURE, ledger), (FIXTURE / "editing-comments.md").read_text(encoding="utf-8"))
        self.assertEqual(
            MODULE.render_landing_page(FIXTURE, ledger, synthesis, run, include_writing=True),
            (FIXTURE / "README.md").read_text(encoding="utf-8"),
        )
        self.assertEqual(
            MODULE.canonical_manifest(FIXTURE, ledger, include_writing=True),
            json.loads((FIXTURE / "review-manifest.json").read_text(encoding="utf-8")),
        )

    def test_suggestions_state_a_paraphrased_repair_once(self) -> None:
        cases = (
            ("Delete one occurrence of the.", "Change the the to the.", "Delete one occurrence of the."),
            (
                "Change 34 percent to 3.4 percent and check the abstract.",
                "Replace 34 percent with 3.4 percent.",
                "Change 34 percent to 3.4 percent and check the abstract.",
            ),
            (
                "Narrow the claim in Section 3.",
                "Narrow the claim in Section 3. Narrow the claim in Section 3.",
                "Narrow the claim in Section 3.",
            ),
            # The fuller version of a step takes the place of the shorter one.
            (
                "Correct the second paragraph.",
                "Replace of with for in the second paragraph.",
                "Replace of with for in the second paragraph.",
            ),
            (
                "Re-estimate Table 2 with standard errors clustered by state. Cite the panel in Section 2.",
                "Re-estimate Table 2 with standard errors clustered by state and report the number of clusters.",
                "Re-estimate Table 2 with standard errors clustered by state and report the number of clusters. "
                "Cite the panel in Section 2.",
            ),
        )
        for what, how, expected in cases:
            with self.subTest(how=how):
                self.assertEqual(MODULE.merge_repair(what, how), expected)
        # Of these two, only the longer one asks for both sets of results.
        both = "Report results with and without controls."
        for pair in ((both, "Report results without controls."), ("Report results without controls.", both)):
            self.assertEqual(MODULE.merge_repair(*pair), both)
        # New implementation detail and contingencies are kept.
        merged = MODULE.merge_repair(
            "Treat the current causal magnitude as provisional and narrow the claim.",
            "Show cohort-time estimates with not-yet-treated controls. If the leads persist, recast the result as descriptive.",
        )
        self.assertIn("Show cohort-time estimates", merged)
        self.assertIn("If the leads persist", merged)
        self.assertEqual(
            MODULE.split_sentences("Encode Pedro H. C. Sant'Anna and A. Colin Cameron. Rebuild it."),
            ["Encode Pedro H. C. Sant'Anna and A. Colin Cameron.", "Rebuild it."],
        )

    def test_suggestions_keep_every_distinct_instruction(self) -> None:
        # Each pair shares most of its words. Before 0.4.0 the report printed
        # one sentence of most of them, and the validator refused others.
        pairs = (
            # From the bundled sample review: the second sentence names a new step.
            (
                "Change 34 percent to 3.4 percent and audit every headline magnitude for decimal consistency.",
                "Replace 34 percent with 3.4 percent and synchronize the chosen log-point or percent transformation across all summaries.",
            ),
            (
                "Correct the record to The Economic Journal, 2011, 121(552):505-532, with the verified DOI.",
                "Replace the journal, year, volume, and issue with the official record and add the verified DOI.",
            ),
            (
                "Report the first-stage F-statistic for the full sample in Table 2.",
                "Report the first-stage F-statistic for the rural sample in Table 2.",
            ),
            (
                "Report the first-stage F-statistic for the 1990 instrument.",
                "Report the first-stage F-statistic for the 2000 instrument.",
            ),
            (
                "Re-estimate Table 2 with standard errors clustered by state.",
                "Re-estimate Table 2 with standard errors clustered by industry, because treatment is assigned at the industry level.",
            ),
            (
                "Cluster the standard errors by municipality in the event study and heterogeneity tables.",
                "Report wild-cluster bootstrap intervals for the event study and heterogeneity tables by municipality.",
            ),
            ("Report clustered standard errors in Table 2.", "Cluster the standard errors in Table 2 by state."),
            ("Report the welfare gain under the baseline calibration.", "Report the welfare gain under the alternative calibration."),
            ("Compare outcomes with the treated group.", "Compare outcomes with the never-treated group."),
            ("Compare outcomes with the treated group.", "Compare outcomes with the newly treated group."),
            ("Compare treated states before 2008 with control states after 2008.", "Compare control states before 2008 with treated states after 2008."),
            ("Correct Table 1 to report medians.", "Correct Table 4 to report medians."),
            ("Correct Table 1.", "Correct Table 10."),
            ("Report the sample.", "Report the sample size."),
            # The second request is narrower, or is a second thing to do.
            ("Report the F statistic.", "Report the F statistic for the rural sample."),
            ("Report the mean wage.", "Report the mean wage by region."),
            ("Delete the claim.", "Delete the claim from the abstract."),
            ("Add controls.", "Add controls to Table 2."),
            ("Report the F statistic.", "Also report the F statistic and its p-value for women."),
            ("Explain how the instrument was chosen.", "Explain why the instrument was chosen."),
            ("State who was surveyed.", "State what was surveyed."),
            ("Move the table to the appendix.", "Move the table from the appendix."),
            ("Cluster the standard errors by state.", "Explain why you cluster the standard errors by state."),
            ("Correct panel A of Table 3.", "Correct panel B of Table 3."),
            ("Report results with controls.", "Report results without controls."),
            ("Report the bounds.", "Report the bounds if the leads persist."),
            ("Report the bounds.", "Should the leads persist, report the bounds."),
            ("Add controls to Table 2.", "Report controls in Table 2."),
            ("Use one lag.", "Use two lags."),
            ("Change the elasticity to 0.5.", "Change the elasticity to -0.5."),
            ("Keep firms with p < 0.05.", "Keep firms with p > 0.05."),
            ("Define $e_{it}$ by firm.", "Define $e_{is}$ by firm."),
            ("Correct the preposition in the second paragraph.", "Replace of with for in the second paragraph."),
            ("Correct the abstract.", "Change that to which."),
            ("Delete the stray comma in the abstract.", "Delete which."),
            ("报告结果。", "报告结果，如果趋势持续。"),
            (
                "Report the sample size and drop the estimates of Table 3.",
                "Report the estimates of Table 3.",
            ),
        )
        for pair in pairs:
            for first, second in (pair, pair[::-1]):
                with self.subTest(first=first, second=second):
                    self.assertEqual(MODULE.merge_repair(first, second), f"{first} {second}")
        self.assertEqual(MODULE.merge_repair("…", "Cluster."), "… Cluster.")
        # Two sentences together do not make a third one redundant.
        three = (
            "Report the IV estimates for men in Table 2. Report the OLS estimates for women in Table 3.",
            "Report the IV estimates for women in Table 3.",
        )
        self.assertEqual(MODULE.merge_repair(*three), " ".join(three))

    def test_dedupe_keeps_short_specific_and_non_latin_sentences(self) -> None:
        merge = MODULE.merge_repair
        # Locators with abbreviations followed by a number stay whole.
        self.assertEqual(
            merge("Narrow the abstract's productivity claim.", "Align it with the estimate on p. 7. Cite Table 4, col. 2."),
            "Narrow the abstract's productivity claim. Align it with the estimate on p. 7. Cite Table 4, col. 2.",
        )
        self.assertEqual(
            MODULE.split_sentences("Align Proposition 1 and its proof in Sec. 3. State the tie on p. 2. See App. B."),
            ["Align Proposition 1 and its proof in Sec. 3.", "State the tie on p. 2.", "See App. B."],
        )
        # Short sentences that add a new instruction, number, quote or identifier are kept.
        kept = (
            ("Report standard errors that allow for correlation within markets.", "Cluster by state."),
            ("Report standard errors that allow for correlation within markets.", "Winsorize at 1%."),
            ("Narrow the claim.", "Drop 'sharply'."),
            ("Correct the citation year to 2011.", "Add the DOI."),
            ("Report the instrument strength.", "Report the first-stage F statistic for each instrument."),
            ("Report the clustering level.", "Cluster at the municipality level (N = 284 clusters)."),
            ("Report standard errors that allow for correlation within markets.", "使用工具变量法并报告第一阶段F统计量。"),
        )
        for what, how in kept:
            self.assertEqual(merge(what, how), f"{what} {how}")
        concern = MODULE.restated_concern_removed(
            "Event-study coefficients come from a fully dynamic TWFE regression.",
            "Negative weights can arise when effects grow over time.",
            "The bias is upward.",
            "Inference is unaffected.",
        )
        self.assertEqual(
            concern,
            "Negative weights can arise when effects grow over time. The bias is upward. Inference is unaffected.",
        )
        self.assertEqual(
            MODULE.restated_concern_removed("命题的边界情形", "均衡在边界处不唯一。", "读者无法判断结论是否稳健。", "仅在2010年以前的样本中成立。"),
            "均衡在边界处不唯一。 读者无法判断结论是否稳健。 仅在2010年以前的样本中成立。",
        )

    def test_report_keeps_short_evidence_boundary_and_locators(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "review"
            shutil.copytree(FIXTURE, target)
            ledger = json.loads((target / "findings.json").read_text(encoding="utf-8"))
            row = ledger["findings"][0]
            row["fix"]["how"] = "Align Proposition 1 and its proof in Sec. 3. Cluster by state."
            row["evidence_boundary"] = "Pre-2010 only."
            report = MODULE.render_report(ledger, MODULE.load(target / "synthesis.json"))
        self.assertIn("Align Proposition 1 and its proof in Sec. 3.", report)
        self.assertIn("Cluster by state.", report)
        self.assertIn("Pre-2010 only.", report)

    def test_concern_prints_the_evidence_limit_only_when_it_is_new(self) -> None:
        row = copy.deepcopy(MODULE.load(FIXTURE / "findings.json")["findings"][0])
        row.update(
            title="Figure 2 does not support parallel trends",
            issue="Productivity was already rising in the three years before connection.",
            why_it_matters="Early districts may have been growing faster, so the estimate can include that growth.",
            reader_effect="",
        )
        cases = (
            # The limit repeats the comment, so it stays in the ledger.
            ("The figure establishes a rise before connection; it does not establish parallel trends.", False),
            ("Figure 2 shows a jump in the year of connection, but it does not support parallel trends.", False),
            # Each of these tells the author something more.
            ("The figure establishes a rise before connection; it does not show whether prices rose too.", True),
            ("The figure shows a gap of 2.1 points; it does not establish parallel trends.", True),
            ("The districts were chosen before 2008.", True),
        )
        for boundary, printed in cases:
            with self.subTest(boundary=boundary):
                row["evidence_boundary"] = boundary
                self.assertEqual(boundary in MODULE.detail_block(1, row), printed)
        # In a small comment it would be a reassuring last sentence.
        row["evidence_boundary"] = "Column 1, which has no controls, is unaffected."
        for change, printed in (
            ({"severity": "critical"}, True), ({"severity": "major"}, True),
            ({"severity": "minor"}, False), ({"severity": "info"}, False),
            ({"severity": "major", "report_channel": "writing"}, False),
        ):
            with self.subTest(change=change):
                self.assertEqual(row["evidence_boundary"] in MODULE.detail_block(1, {**row, **change}), printed)
        # A Concern is never left empty.
        row.update(severity="minor", why_it_matters="", evidence_boundary=cases[0][0])
        self.assertIn(cases[0][0], MODULE.detail_block(1, row))

    def test_concern_drops_sentences_that_restate_the_issue(self) -> None:
        concern = MODULE.restated_concern_removed(
            "Table 1 reports an employee mean above the employee maximum.",
            "A mean cannot exceed the maximum, so at least one cell or label is wrong.",
            "Readers cannot trust the descriptive statistics that frame the sample.",
            "Table 1 reports an employee mean that is above the employee maximum.",
        )
        self.assertIn("A mean cannot exceed the maximum", concern)
        self.assertIn("Readers cannot trust", concern)
        self.assertNotIn("Table 1 reports", concern)
        # A sentence that shares most words with the issue can still say something new.
        self.assertEqual(
            MODULE.restated_concern_removed(
                "The elasticity is identified from variation across states.",
                "Prices differ across states for other reasons.",
                "The elasticity is not identified from variation across states.",
            ),
            "Prices differ across states for other reasons. "
            "The elasticity is not identified from variation across states.",
        )

    def test_verbatim_quotes_rejoin_pdf_line_breaks(self) -> None:
        row = {
            "id": "QUOTE-01",
            "display_evidence_id": "EV-1",
            "evidence": [{
                "id": "EV-1", "representation": "verbatim",
                "excerpt": "Proposition 1 predicts that gains rise with communication intensity. Table 4 confirms this\nsharply.",
                "locator": {"section": "6"},
            }],
        }
        with mock.patch.object(MODULE, "evidence_text", return_value=row["evidence"][0]["excerpt"]), \
                mock.patch.object(MODULE, "display_evidence", return_value=row["evidence"][0]):
            rendered = MODULE.relevant_evidence(row)
        self.assertEqual(
            rendered,
            "> Proposition 1 predicts that gains rise with communication intensity. Table 4 confirms this sharply.",
        )
        row["evidence"][0]["excerpt"] = "Effects on labor-\r\nmarket entry and employ-\nment are small.\r\nWages rise -\n Table 2."
        with mock.patch.object(MODULE, "evidence_text", return_value=row["evidence"][0]["excerpt"]), \
                mock.patch.object(MODULE, "display_evidence", return_value=row["evidence"][0]):
            rendered = MODULE.relevant_evidence(row)
        self.assertEqual(rendered, "> Effects on labor-market entry and employ-ment are small. Wages rise - Table 2.")

    def test_comparator_citation_names_venue_and_doi(self) -> None:
        citation = MODULE._source_citation({
            "id": "EXT-01",
            "title": "Broadband upgrade and firm performance in rural areas",
            "url": "https://doi.org/10.1016/j.regsciurbeco.2019.03.002",
            "bibliographic_metadata": {
                "authors": [
                    {"name": "Giulia Canzian"}, {"name": "Samuele Poy"}, {"name": "Simone Schüller"},
                ],
                "publication_date": "2019-07-01",
                "venue": "Regional Science and Urban Economics",
                "identifiers": [{"scheme": "doi", "value": "10.1016/j.regsciurbeco.2019.03.002"}],
            },
        })
        self.assertTrue(citation.startswith("Giulia Canzian, Samuele Poy, and Simone Schüller (2019), [Broadband"))
        self.assertTrue(citation.endswith(", Regional Science and Urban Economics, doi:10.1016/j.regsciurbeco.2019.03.002"))

    def test_citation_year_belongs_to_the_version_whose_venue_is_printed(self) -> None:
        # Karlan et al. circulated in 2010 and appeared in Management Science in 2016.
        dates = {"first_public_date": "2010-07-01", "publication_date": "2016-12-01"}
        for metadata, year in (
            (dates, "2016"),
            ({"first_public_date": "2010-07-01", "publication_date": None}, "2010"),
        ):
            with self.subTest(year=year):
                citation = MODULE._source_citation({
                    "id": "EXT-01", "title": "How Reminders Increase Saving",
                    "bibliographic_metadata": {
                        **metadata, "authors": [{"name": "Dean Karlan"}], "venue": "Management Science",
                    },
                })
                self.assertEqual(citation, f"Dean Karlan ({year}), How Reminders Increase Saving, Management Science")

    def test_each_suggested_revision_follows_its_own_study(self) -> None:
        def source(number: int) -> dict:
            return {"id": f"EXT-0{number}", "title": f"Study {number}", "stable_id": f"doi:10.1/{number}"}

        def comparison(number: int, relation: str) -> dict:
            return {
                "id": f"LIT-CMP-0{number}", "source_id": f"EXT-0{number}", "claim_id": "LIT-CLM-01",
                "relation_type": relation, "assessment_state": "supported",
                "source_contribution": f"Study {number} reports a gain", "overlap": f"Study {number} asks the same",
                "surviving_difference": f"Study {number} uses bank records",
            }

        def screening(number: int, *comparisons: int, change: str) -> dict:
            return {
                "id": f"LIT-SCR-0{number}", "comparison_ids": [f"LIT-CMP-0{item}" for item in comparisons],
                "materiality": "material", "materiality_effect": "narrows_contribution",
                "disposition": "material_prior_work", "recommended_change": change,
            }

        lines = MODULE.contribution_comparison_lines({
            "schema_version": "0.4",
            "sources": [source(1), source(2), source(3)],
            "frontier_audit": {
                "work_families": [],
                "claim_assessments": [{
                    "id": "LIT-CLM-01", "claim_text": "Reminders raise saving everywhere",
                    "assessment": "contradicted", "assessment_note": "Study 2 finds no gain",
                    "fair_restatement": "Reminders raised saving in one factory.",
                }],
                # The closest study is printed first, whatever the order here.
                "literature_comparisons": [
                    comparison(1, "adjacent_contribution"), comparison(2, "closest_antecedent"),
                    comparison(3, "material_overlap"),
                ],
                "candidate_screening": [
                    screening(1, 1, change="Compare the sizes."),
                    screening(2, 2, change="Cite Study 2 first."),
                    screening(3, 3, change="Compare the sizes."),
                ],
            },
        })
        text = "\n".join(lines)
        self.assertEqual(
            [line.split(".")[0] for line in lines if line.startswith("**Study") or line.startswith("**Suggested")],
            ["**Study 2", "**Suggested revision:** Cite Study 2 first",
             "**Study 3", "**Suggested revision:** Compare the sizes", "**Study 1"],
        )
        self.assertEqual(text.count("Compare the sizes."), 1)
        self.assertNotIn("Suggested revisions", text)

    def test_author_artifacts_have_compact_cross_navigation(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        report = MODULE.render_report(ledger, synthesis)
        writing = MODULE.render_writing_report(FIXTURE, ledger)
        for rendered in (report, writing):
            self.assertEqual(rendered.count(MODULE.NAVIGATION_START), 1)
            self.assertIn("[Start here](README.md)", rendered)
            self.assertIn("[Revision plan](fix-plan.md)", rendered)

    def test_internal_ids_and_verification_labels_stay_out_of_visible_report_copy(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        report = MODULE.render_report(ledger, synthesis)
        writing = MODULE.render_writing_report(FIXTURE, ledger)
        visible_report = re.sub(r"<!--.*?-->", "", report, flags=re.DOTALL)
        visible_writing = re.sub(r"<!--.*?-->", "", writing, flags=re.DOTALL)
        for visible in (visible_report, visible_writing):
            self.assertNotRegex(visible, r"\b(?:LOGIC|WRT)-\d{2}\b")
        for audit_label in ("Linked findings", "verified render", "**Result:**", "**Checked:**"):
            self.assertNotIn(audit_label, visible_writing)
            self.assertNotIn(audit_label, visible_report)
        self.assertIn(
            "The main concern can be corrected with the data or model in hand, but the conclusion may have to change.",
            visible_report,
        )
        self.assertIn("The proposition characterizes the model's comparative static.", visible_writing)

    def test_landing_page_is_viewer_optional_and_maps_manifest_documents(self) -> None:
        landing = MODULE.render_landing_page(
            FIXTURE,
            MODULE.load(FIXTURE / "findings.json"),
            MODULE.load(FIXTURE / "synthesis.json"),
            MODULE.load(FIXTURE / "run.json"),
            include_writing=True,
        )
        self.assertIn("contain the full review", landing)
        self.assertIn("local Review Desk is optional", landing)
        self.assertNotIn("evidence/reconstruction.md", landing)
        self.assertIn("## What was reviewed", landing)
        self.assertIn("## What could not be checked", landing)
        self.assertIn("## Review files", landing)
        self.assertIn("1 source fully read", landing)
        self.assertNotIn("## Assessment Boundary", landing)
        for internal_label in ("Audit trail", "SHA-256", "schema_version", "finalization receipt"):
            self.assertNotIn(internal_label, landing)

    def test_active_rows_are_globally_severity_first_even_when_ranks_are_stale(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        base = json.loads(json.dumps(ledger["findings"][0]))
        rows = []
        for finding_id, severity, role, rank in (
            ("MINOR-01", "minor", "potentially_dispositive", 1),
            ("CRIT-01", "critical", "potentially_dispositive", 99),
            ("MAJOR-02", "major", "revision_value", 2),
            ("MAJOR-01", "major", "potentially_dispositive", 50),
        ):
            row = json.loads(json.dumps(base))
            row.update({
                "id": finding_id,
                "severity": severity,
                "decision_role": role,
                "importance_rank": rank,
                "report_channel": "substance",
            })
            rows.append(row)
        ledger["findings"] = rows
        self.assertEqual(
            [row["id"] for row in MODULE.active_rows(ledger, "substance")],
            ["CRIT-01", "MAJOR-01", "MAJOR-02", "MINOR-01"],
        )

    def test_prior_round_progress_is_opening_context_and_an_overview_document(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            run_path = target / "run.json"
            run = json.loads(run_path.read_text(encoding="utf-8"))
            run["prior_round"] = {
                "prior_findings_path": "evidence/prior-round/prior-findings.json",
                "review_actions_path": "evidence/prior-round/review-actions.json",
                "revision_tasks_path": "evidence/prior-round/revision-tasks.json",
                "agent_response_path": None,
            }
            run_path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
            reconciliation = {
                "review_id": run["review_id"],
                "records": [
                    {"outcome": "resolved"},
                    {"outcome": "partly_resolved"},
                    {"outcome": "unchanged"},
                    {"outcome": "superseded"},
                    {"outcome": "user_excluded"},
                ],
                "new_finding_ids": ["NEW-01", "NEW-02"],
            }
            evidence = target / "evidence"
            (evidence / "round-reconciliation.json").write_text(
                json.dumps(reconciliation, indent=2) + "\n",
                encoding="utf-8",
            )
            (evidence / "round-reconciliation.md").write_text(
                "# What Changed Since the Prior Review\n\nReviewer-owned evidence.\n",
                encoding="utf-8",
            )

            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            report = (target / "report.md").read_text(encoding="utf-8")
            self.assertIn("## Progress since the prior review", report)
            self.assertIn("1 prior comment resolved", report)
            self.assertIn("3 prior comments still active", report)
            self.assertIn("1 prior comment set aside by the author", report)
            self.assertIn("2 new issues", report)
            self.assertLess(
                report.index("## Progress since the prior review"),
                report.index("## Recommendation and main grounds"),
            )

            manifest = json.loads(
                (target / "review-manifest.json").read_text(encoding="utf-8")
            )
            progress = next(
                row
                for row in manifest["documents"]
                if row["path"] == "evidence/round-reconciliation.md"
            )
            self.assertEqual(progress, {
                "id": "round-progress",
                "title": "What changed since the prior review",
                "group": "overview",
                "path": "evidence/round-reconciliation.md",
                "order": 20,
            })
            paths = [row["path"] for row in manifest["documents"]]
            self.assertLess(paths.index("report.md"), paths.index(progress["path"]))
            self.assertLess(paths.index(progress["path"]), paths.index("editing-comments.md"))
            landing = (target / "README.md").read_text(encoding="utf-8")
            self.assertIn("[what changed since the prior review]", landing)

            checked = subprocess.run(
                [sys.executable, str(SCRIPT), str(target), "--check"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_prior_round_report_generation_requires_reconciliation_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            run_path = target / "run.json"
            run = json.loads(run_path.read_text(encoding="utf-8"))
            run["prior_round"] = {
                "prior_findings_path": "evidence/prior-round/prior-findings.json",
                "review_actions_path": "evidence/prior-round/review-actions.json",
                "revision_tasks_path": "evidence/prior-round/revision-tasks.json",
                "agent_response_path": None,
            }
            run_path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
            (target / "evidence" / "round-reconciliation.json").write_text(
                json.dumps({
                    "review_id": run["review_id"],
                    "records": [],
                    "new_finding_ids": [],
                }, indent=2) + "\n",
                encoding="utf-8",
            )

            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(
                "run.json.prior_round requires evidence/round-reconciliation.md",
                result.stderr,
            )

    def test_generator_creates_required_v3_manifest_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            (target / "review-manifest.json").unlink()
            result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads((target / "review-manifest.json").read_text(encoding="utf-8"))
            paths = [row["path"] for row in manifest["documents"]]
            self.assertEqual(paths, ["README.md", "report.md", "editing-comments.md", "fix-plan.md"])
            self.assertFalse(any(path.startswith("evidence/") for path in paths))
            self.assertNotIn("synthetic-paper.md", paths)

    def test_generator_rejects_nonportable_manifest_document_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            manifest_path = target / "review-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["documents"].append({
                "id": "reserved-document",
                "title": "Reserved document",
                "group": "audit",
                "path": "evidence/NUL.md",
                "order": 999,
            })
            manifest_path.write_text(
                json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
            )
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("canonical relative path", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_absence_scope_has_displayable_evidence(self) -> None:
        row = {"id": "LOGIC-01", "evidence": [{"type": "absence_scope", "content": None, "scope_checked": "Sections 1-4"}]}
        self.assertIn("Sections 1-4", MODULE.evidence_text(row))

    def test_clean_synthesis_has_explicit_none_statement(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        synthesis["principal_concerns"] = []
        synthesis["other_major_finding_ids"] = []
        ledger["findings"][0].update(severity="minor", decision_role="revision_value", essential=False)
        rendered = MODULE.render_report(ledger, synthesis)
        self.assertIn("No issue found in this review would prevent publication by itself.", rendered)
        self.assertIn("No other issue is likely to change the overall assessment.", rendered)
        self.assertIn("Nothing in this review overturns the main claim. The comments ask for smaller corrections.", rendered)

    def test_verified_material_comparators_are_named_in_the_referee_report(self) -> None:
        external = {
            "schema_version": "0.4",
            "sources": [
                {
                    "id": "EXT-01",
                    "stable_id": "doi:10.1000/closest",
                    "title": "A Synthetic Closest Result",
                    "url": "https://example.org/closest",
                    "bibliographic_metadata": {
                        "authors": [
                            {"name": "Alex Example"},
                            {"name": "Blair Example"},
                            {"name": "Casey Example"},
                        ],
                        "first_public_date": "2024-03-15",
                        "work_family_id": "WORK-01",
                    },
                },
                {
                    "id": "EXT-02",
                    "stable_id": "repec:old-version",
                    "title": "An Earlier Version of the Synthetic Result",
                    "url": "https://example.org/earlier",
                    "bibliographic_metadata": {
                        "authors": [{"name": "Alex Example"}],
                        "first_public_date": "2023-06-01",
                        "work_family_id": "WORK-01",
                    },
                },
            ],
            "frontier_audit": {
                "work_families": [{
                    "id": "WORK-01",
                    "member_source_ids": ["EXT-01", "EXT-02"],
                    "preferred_source_id": "EXT-01",
                }],
                "claim_assessments": [{
                    "id": "LIT-CLM-01",
                    "claim_text": "This is the first paper to characterize the equality boundary.",
                    "assessment": "supported_if_narrowed",
                    "assessment_note": "The earlier work establishes the same boundary result.",
                    "fair_restatement": "The paper extends the boundary result to a broader environment.",
                }],
                "candidate_screening": [{
                    "id": "LIT-SCR-01",
                    "comparison_ids": ["LIT-CMP-01", "LIT-CMP-02"],
                    "materiality": "material",
                    "materiality_effect": "narrows_contribution",
                    "disposition": "material_prior_work",
                    "recommended_change": "Compare the assumptions and application directly, then remove the priority claim.",
                }],
                "literature_comparisons": [
                    {
                        "id": "LIT-CMP-01",
                        "source_id": "EXT-01",
                        "claim_id": "LIT-CLM-01",
                        "relation_type": "closest_antecedent",
                        "assessment_state": "supported",
                        "source_contribution": "The prior paper establishes the same boundary result",
                        "overlap": "Both papers characterize the equality boundary",
                        "surviving_difference": "The reviewed paper applies the result to a broader environment",
                    },
                    {
                        "id": "LIT-CMP-02",
                        "source_id": "EXT-02",
                        "claim_id": "LIT-CLM-01",
                        "relation_type": "material_overlap",
                        "assessment_state": "supported",
                        "source_contribution": "The working-paper version proves the same result",
                        "overlap": "The proof object is the same",
                        "surviving_difference": "The reviewed paper studies a different application",
                    },
                ],
            },
        }

        rendered = MODULE.render_report(
            MODULE.load(FIXTURE / "findings.json"),
            MODULE.load(FIXTURE / "synthesis.json"),
            external_sources=external,
        )

        self.assertIn("## Closest literature and key differences", rendered)
        self.assertNotIn("## Contribution and closest literature", rendered)
        self.assertIn("Alex Example, Blair Example, and Casey Example (2024)", rendered)
        self.assertIn("[A Synthetic Closest Result](<https://example.org/closest>)", rendered)
        self.assertNotIn("An Earlier Version of the Synthetic Result", rendered)
        self.assertEqual(rendered.count("A Synthetic Closest Result"), 1)
        self.assertIn("is convincing only in a narrower form", rendered)
        self.assertIn("A more defensible formulation is", rendered)
        self.assertIn(
            "The paper claims, in short: This is the first paper to characterize the equality boundary. "
            "That claim is convincing only in a narrower form. The earlier work",
            rendered,
        )
        # What the two papers share stays in the evidence file.
        self.assertNotIn("Both papers characterize", rendered)
        self.assertNotIn("The proof object is the same", rendered)
        self.assertLess(
            rendered.index("The paper claims, in short:"),
            rendered.index("A Synthetic Closest Result"),
        )
        self.assertNotIn("The manuscript states:", rendered)
        self.assertNotIn("The paper would be on firmer ground with this formulation", rendered)
        self.assertIn("**Suggested revision:** Compare the assumptions", rendered)
        self.assertIn("Compare the assumptions and application directly", rendered)
        self.assertNotIn("The verified comparisons below", rendered)
        self.assertNotIn("The overlap is specific", rendered)
        self.assertNotIn("The reviewed paper remains distinct because", rendered)
        self.assertNotIn("The contribution is convincing only in a narrower form.", rendered)
        self.assertNotIn("This comparison changes the manuscript's framing", rendered)
        self.assertNotIn("LIT-CMP-01", rendered)
        self.assertLess(
            rendered.index("## Is the argument convincing?"),
            rendered.index("## Closest literature and key differences"),
        )
        self.assertLess(
            rendered.index("## Closest literature and key differences"),
            rendered.index("## Detailed Comments"),
        )

        multiple_claims = json.loads(json.dumps(external))
        multiple_claims["frontier_audit"]["claim_assessments"].append({
            "id": "LIT-CLM-02",
            "claim_text": "The application is entirely new to this literature.",
            "assessment": "positioning_incomplete",
            "assessment_note": "The prior paper studies a neighboring application.",
            "fair_restatement": "The paper develops a broader application of the known result.",
        })
        multiple_claims["frontier_audit"]["literature_comparisons"].append({
            "id": "LIT-CMP-03",
            "source_id": "EXT-01",
            "claim_id": "LIT-CLM-02",
            "relation_type": "material_overlap",
            "assessment_state": "supported",
            "source_contribution": "The prior paper develops a neighboring application",
            "overlap": "Both applications use the same boundary result",
            "surviving_difference": "The manuscript studies a broader environment",
        })
        multiple_claims["frontier_audit"]["candidate_screening"][0][
            "comparison_ids"
        ].append("LIT-CMP-03")
        comparison_text = "\n".join(
            MODULE.contribution_comparison_lines(multiple_claims)
        )
        self.assertIn(
            "The literature bears on these claims of the paper:\n\n"
            "1. This is the first paper to characterize the equality boundary. That claim is convincing only",
            comparison_text,
        )
        self.assertIn(
            "\n2. The application is entirely new to this literature. The prior paper studies a neighboring application. ",
            comparison_text,
        )
        self.assertNotIn("The paper claims", comparison_text)
        self.assertNotIn("That claim may hold", comparison_text)

        # A sentence of the paper is quoted, across the line breaks of its text layer.
        manuscript = "We ask a question. This is the first\npaper to charac-\nterize the equality boundary. It is long."
        self.assertIn(
            "The paper claims: “This is the first paper to characterize the equality boundary.” That claim is",
            "\n".join(MODULE.contribution_comparison_lines(external, manuscript=manuscript)),
        )
        # So is a sentence that carries TeX commands in the source.
        tex = r"This is \emph{the first} paper to characterize~the \textbf{equality} boundary."
        self.assertIn(
            "The paper claims: “This is the first paper to characterize the equality boundary.” That claim is",
            "\n".join(MODULE.contribution_comparison_lines(external, manuscript=tex)),
        )
        quoted = "\n".join(MODULE.contribution_comparison_lines(multiple_claims, manuscript=manuscript))
        self.assertIn("1. “This is the first paper to characterize the equality boundary.” That claim is", quoted)
        self.assertIn("\n2. The application is entirely new to this literature. The prior", quoted)
        summary = json.loads(json.dumps(external))
        summary["frontier_audit"]["claim_assessments"][0]["claim_text"] = "The manuscript presents the boundary as new."
        self.assertTrue(MODULE.contribution_comparison_lines(summary)[0].startswith("The manuscript presents the"))
        self.assertNotIn("Taken together, these comparisons change", comparison_text)

        external["frontier_audit"]["claim_assessments"][0]["assessment_note"] = (
            "EXT-01 establishes the same result."
        )
        with self.assertRaisesRegex(ValueError, "reader-facing prose rather than internal identifiers"):
            MODULE.contribution_comparison_lines(external)

        external["frontier_audit"]["claim_assessments"][0]["assessment_note"] = (
            "WORK-99 establishes the same result."
        )
        with self.assertRaisesRegex(ValueError, "WORK-99"):
            MODULE.contribution_comparison_lines(external)

        external["frontier_audit"]["claim_assessments"][0]["assessment_note"] = (
            "The earlier work establishes the same boundary result."
        )
        external["frontier_audit"]["claim_assessments"][0]["claim_text"] = (
            "EXT-01 already studies this boundary."
        )
        with self.assertRaisesRegex(ValueError, "reader-facing prose rather than internal identifiers"):
            MODULE.contribution_comparison_lines(external)

    def test_manuscript_text_holds_only_the_paper(self) -> None:
        text = MODULE.manuscript_text(FIXTURE)
        self.assertIn("The equilibrium action is unique for every parameter value.", text)
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(MODULE.manuscript_text(Path(temporary)), "")

    def test_context_only_supported_comparison_stays_out_of_referee_report(self) -> None:
        external = {
            "schema_version": "0.4",
            "sources": [{
                "id": "EXT-01",
                "title": "Related Background",
                "url": "https://example.org/background",
                "stable_id": "doi:10.1000/background",
                "bibliographic_metadata": {
                    "authors": [{"name": "A. Example"}],
                    "first_public_date": "2020-01-01",
                    "work_family_id": "WORK-01",
                },
            }],
            "frontier_audit": {
                "work_families": [{
                    "id": "WORK-01",
                    "member_source_ids": ["EXT-01"],
                    "preferred_source_id": "EXT-01",
                }],
                "claim_assessments": [{
                    "id": "LIT-CLM-01",
                    "claim_text": "The paper studies this mechanism in a new setting.",
                    "assessment": "materially_overstated",
                    "assessment_note": "The source studies a neighboring mechanism.",
                    "fair_restatement": "The paper studies the mechanism in this setting.",
                }],
                "candidate_screening": [{
                    "id": "LIT-SCR-01",
                    "comparison_ids": ["LIT-CMP-01"],
                    "materiality": "context",
                    "materiality_effect": "context_only",
                    "disposition": "background",
                    "recommended_change": None,
                }],
                "literature_comparisons": [{
                    "id": "LIT-CMP-01",
                    "source_id": "EXT-01",
                    "claim_id": "LIT-CLM-01",
                    "relation_type": "adjacent_contribution",
                    "assessment_state": "supported",
                    "source_contribution": "The source studies a neighboring mechanism.",
                    "overlap": "Both papers use the same broad economic setting.",
                    "surviving_difference": "The manuscript asks a different substantive question.",
                }],
            },
        }

        self.assertEqual(MODULE.contribution_comparison_lines(external), [])

    def test_bounded_or_background_literature_is_not_promoted_as_a_verified_comparator(self) -> None:
        external = MODULE.load(FIXTURE / "evidence" / "external-sources.json")
        rendered = MODULE.render_report(
            MODULE.load(FIXTURE / "findings.json"),
            MODULE.load(FIXTURE / "synthesis.json"),
            external_sources=external,
        )
        self.assertNotIn("## Closest literature and key differences", rendered)
        self.assertNotIn("## Contribution and closest literature", rendered)

    def test_upgrade_condition_lead_in_is_grammatical_with_imperative_bullets(self) -> None:
        rendered = MODULE.render_report(
            MODULE.load(FIXTURE / "findings.json"),
            MODULE.load(FIXTURE / "synthesis.json"),
        )
        self.assertIn("The assessment would improve with these revisions:\n\n- State", rendered)
        self.assertNotIn("The assessment would improve if the revision:", rendered)

    def test_constructive_feedback_combines_direction_and_implementation(self) -> None:
        row = {"fix": {"what": "Narrow the claim.", "how": "Revise the abstract and conclusion."}}
        self.assertEqual(
            MODULE.constructive_feedback(row),
            "Narrow the claim. Revise the abstract and conclusion.",
        )

    def test_constructive_feedback_removes_obvious_overlap(self) -> None:
        row = {"fix": {"what": "Add a tie-breaking rule and state it in Proposition 1.", "how": "Add a tie-breaking rule."}}
        self.assertEqual(
            MODULE.constructive_feedback(row),
            "Add a tie-breaking rule and state it in Proposition 1.",
        )

    def test_generated_detail_has_one_recommendation_field(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        report = MODULE.render_report(ledger, MODULE.load(FIXTURE / "synthesis.json"))
        self.assertIn("**Suggestions**:", report)
        self.assertIn("**Relevant text**:", report)
        self.assertIn("**Concern**:", report)
        self.assertNotIn("**Possible fix**:", report)

    def test_current_writing_report_drops_legacy_reference_section(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        report = MODULE.render_writing_report(FIXTURE, ledger)
        self.assertNotIn("References and citation integrity", report)
        self.assertNotIn("Reference accuracy and citation support", report)

    def test_current_writing_report_replaces_adversarial_stale_preamble(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            report_path = target / "editing-comments.md"
            report_path.write_text(
                "# Editing comments\n\n"
                "## Assessment Boundary\n\nStale internal scope prose.\n\n"
                "## Journal fit and submission strategy\n\nUnrequested stale advice.\n\n"
                "## Detailed Editing Comments (0)\n",
                encoding="utf-8",
            )

            stale_check = subprocess.run(
                [sys.executable, str(SCRIPT), str(target), "--check"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(stale_check.returncode, 0)
            self.assertIn("not synchronized with canonical JSON state", stale_check.stderr)

            generated = subprocess.run(
                [sys.executable, str(SCRIPT), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(generated.returncode, 0, generated.stderr)
            report = report_path.read_text(encoding="utf-8")
            self.assertNotIn("Assessment Boundary", report)
            self.assertNotIn("Unrequested stale advice", report)
            self.assertNotIn("## Journal fit and submission strategy", report)
            self.assertIn("## Style and writing improvements", report)

    def test_journal_fit_renders_only_from_explicit_requested_addon(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            run_path = target / "run.json"
            run = json.loads(run_path.read_text(encoding="utf-8"))
            run["requested_addons"] = ["journal_fit"]
            run_path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
            writing_path = target / "evidence" / "writing.json"
            writing = json.loads(writing_path.read_text(encoding="utf-8"))
            writing["venue_fit"].update({
                "status": "bounded",
                "current_contribution_bar": "A current venue-specific bar could not be verified.",
                "revision_contingent_bar": "Reassess after current venue evidence becomes available.",
                "recommended_strategy": "Do not name a target until the bounded search can be completed.",
            })
            writing_path.write_text(json.dumps(writing, indent=2) + "\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = (target / "editing-comments.md").read_text(encoding="utf-8")
            self.assertIn("## Journal fit and submission strategy", report)
            self.assertIn("A current venue-specific bar could not be verified.", report)
            self.assertIn("**Related comments:** —", report)

    def test_current_journal_fit_requires_https_and_nonfuture_dates(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        run = MODULE.load(FIXTURE / "run.json")
        run["requested_addons"] = ["journal_fit"]
        base_writing = MODULE.load(FIXTURE / "evidence" / "writing.json")
        base_writing["venue_fit"].update({
            "status": "assessed",
            "as_of_date": "2024-06-01",
            "current_contribution_bar": "The current paper meets a specialized field-journal bar.",
            "revision_contingent_bar": "The paper could reach a broader field audience after revision.",
            "recommended_strategy": "Revise first, then submit to the best-matched field journal.",
            "candidates": [{
                "journal": "Example Economics Journal",
                "category": "credible_target_after_revision",
                "official_scope_url": "https://example.org/journal/scope",
                "recent_comparator_urls": ["https://example.org/article/1"],
                "fit": "The journal publishes papers on the manuscript's core question.",
                "mismatch": "The present evidence base is narrower than recent comparators.",
                "required_changes": "Clarify the contribution and strengthen the main validation exercise.",
                "evidence_date": "2024-05-31",
            }],
        })
        rendered = MODULE.render_current_writing_report(ledger, base_writing, run)
        self.assertIn("https://example.org/journal/scope", rendered)

        mutations = (
            ("official HTTP URL", lambda venue: venue["candidates"][0].__setitem__(
                "official_scope_url", "http://example.org/journal/scope"
            )),
            ("script comparator URL", lambda venue: venue["candidates"][0].__setitem__(
                "recent_comparator_urls", ["javascript:alert(1)"]
            )),
            ("future assessment date", lambda venue: venue.__setitem__(
                "as_of_date", "9999-12-31"
            )),
            ("post-assessment evidence date", lambda venue: venue["candidates"][0].__setitem__(
                "evidence_date", "2024-06-02"
            )),
        )
        for label, mutate in mutations:
            with self.subTest(label=label):
                writing = json.loads(json.dumps(base_writing))
                mutate(writing["venue_fit"])
                with self.assertRaises(ValueError):
                    MODULE.render_current_writing_report(ledger, writing, run)

    def test_copyedit_inventory_lists_only_corrections_and_gaps(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        run = MODULE.load(FIXTURE / "run.json")
        writing = MODULE.load(FIXTURE / "evidence" / "writing.json")
        issue = writing["mechanics"][0]

        def inventory(*rows: dict) -> str:
            draft = {**writing, "mechanics": [{**issue, **row} for row in rows]}
            report = MODULE.render_current_writing_report(ledger, draft, run)
            section = report.split("## Mechanics and copyedit inventory\n\n", 1)[1].split("\n## ", 1)[0]
            return re.sub(r"<!--.*?-->\n?", "", section)

        clean = {"kind": "punctuation", "status": "checked_clean_group", "occurrences": [], "finding_ids": []}
        bounded = {**clean, "kind": "hyphenation", "status": "bounded", "notes": "The scan blurs the hyphens on p. 4"}
        text = inventory(
            {"kind": "other", "notes": "Confirmed on the page image. Use the singular throughout."},
            clean, bounded, {"kind": "other", "finding_ids": [], "notes": "Checked in the source."},
        )
        self.assertEqual(re.findall(r"^### .+$", text, re.MULTILINE), ["### 1. Hyphenation", "### 2. Further corrections"])
        self.assertTrue(inventory({"kind": "other"}).startswith("### 1. Corrections\n"))
        self.assertIn("This category could not be fully checked. The scan blurs the hyphens on p. 4.", text)
        self.assertNotIn("Punctuation", text)
        self.assertNotIn("No correction is needed in this category", text)
        self.assertNotIn("for the full explanation", text)
        # Process notes stay in the ledger. Advice to the author is printed.
        self.assertNotIn("page image", text)
        self.assertNotIn("Checked in the source", text)
        self.assertIn("Use the singular throughout.", text)
        for advice in (
            "The word extraction is misspelled twice; correct both.",
            "Checked against Table 2, the number should be 0.34.",
            "The rendering of the minus sign needs math mode.",
        ):
            self.assertIn(advice, inventory({"notes": advice}))
        # Only a correction without its own comment is explained here.
        self.assertEqual(text.count("**Why it matters:**"), 1)
        # A bounded kind says so even when some corrections were found.
        partial = inventory({"status": "bounded", "notes": "Two pages were unreadable."})
        self.assertIn("Replace “", partial)
        self.assertIn("This category could not be fully checked. Two pages were unreadable.", partial)
        self.assertIn("No correction to grammar", inventory(clean))

    def test_editing_report_names_related_comments_of_both_reports(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        writing = MODULE.load(FIXTURE / "evidence" / "writing.json")
        run = MODULE.load(FIXTURE / "run.json")
        first = next(row for row in ledger["findings"] if row["id"] == "LOGIC-01")
        ledger["findings"].append({**first, "id": "LOGIC-02", "severity": "minor", "title": "A second point"})
        writing["section_audit"][0]["finding_ids"] = ["WRT-01", "LOGIC-02", "LOGIC-01", "LOGIC-02"]
        writing["consistency_groups"][0]["finding_ids"] = ["LOGIC-02"]
        writing["mechanics"][0]["finding_ids"] = ["LOGIC-01", "WRT-01"]
        report = MODULE.render_current_writing_report(ledger, writing, run)
        self.assertIn("| Comments 1 and 2; editing comment 1 |", report)
        self.assertIn("| Comment 2 |", report)
        self.assertIn("See Comment 1; editing comment 1.", report)
        self.assertNotIn("Related comment |", report)
        self.assertNotIn("Related comment;", report)
        for kind in ("section_audit", "mechanics"):
            with self.subTest(kind=kind):
                draft = copy.deepcopy(writing)
                draft[kind][0]["finding_ids"] = ["LOGIC-09"]
                with self.assertRaisesRegex(ValueError, rf"{kind}\[0\]\.finding_ids names LOGIC-09"):
                    MODULE.render_current_writing_report(ledger, draft, run)

    def test_the_terminology_table_lists_only_what_needs_a_change(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        writing = MODULE.load(FIXTURE / "evidence" / "writing.json")
        run = MODULE.load(FIXTURE / "run.json")
        row = writing["consistency_groups"][0]
        table = "| Object | Status |"
        report = MODULE.render_current_writing_report(ledger, writing, run)
        self.assertNotIn(table, report)
        self.assertIn("\n\nChecked and used consistently: equilibrium action.\n\n## Tables and figures", report)
        writing["consistency_groups"] += [
            {**row, "object": "payoff"},
            {**row, "object": "tie rule", "status": "issue", "finding_ids": ["WRT-01"]},
        ]
        report = MODULE.render_current_writing_report(ledger, writing, run)
        self.assertIn(table, report)
        self.assertIn("| tie rule | issue |", report)
        self.assertNotIn("| payoff |", report)
        self.assertIn("Checked and used consistently: equilibrium action; payoff.", report)

    def test_structured_style_and_redundancy_rows_are_rendered(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        writing = MODULE.load(FIXTURE / "evidence" / "writing.json")
        run = MODULE.load(FIXTURE / "run.json")
        writing["style_suggestions"].append({
            "id": "STYLE-01",
            "locator": "Introduction, paragraph 2",
            "current_problem": "The paragraph opens with procedural signposting.",
            "suggested_revision": "Open with the economic result and move procedure second.",
            "priority": "recommended",
            "finding_ids": [],
        })
        writing["redundancy_map"].append({
            "idea": "The boundary case motivates the contribution.",
            "locations": ["Introduction", "Conclusion"],
            "recommended_home": "Keep the full explanation in the introduction and shorten the conclusion recap.",
            "finding_ids": [],
        })
        report = MODULE.render_current_writing_report(ledger, writing, run)
        self.assertIn("The paragraph opens with procedural signposting.", report)
        self.assertIn("Open with the economic result and move procedure second.", report)
        self.assertIn("The boundary case motivates the contribution.", report)
        self.assertIn("shorten the conclusion recap", report)

    def test_author_reports_hide_machine_locators_but_keep_canonical_provenance(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        writing = MODULE.load(FIXTURE / "evidence" / "writing.json")
        run = MODULE.load(FIXTURE / "run.json")
        occurrence = writing["mechanics"][0]["occurrences"][0]
        raw_locator = "PDF p. 4, bbox 1,2,3,4, block SRC-01-PDF-B0247"
        occurrence["locator"] = raw_locator
        occurrence["reader_locator"] = "Section 3, paragraph 2"
        writing["mechanics"][0]["locator"] = raw_locator

        report = MODULE.render_current_writing_report(ledger, writing, run)
        self.assertIn("**Section 3, paragraph 2:** Replace", report)
        self.assertNotIn("bbox", report)
        self.assertNotIn("SRC-01", report)
        # Projection must not rewrite the canonical evidence object.
        self.assertEqual(occurrence["locator"], raw_locator)

        row = json.loads(json.dumps(ledger["findings"][0]))
        row["evidence"][0]["locator"]["section"] = raw_locator
        block = MODULE.detail_block(1, row)
        self.assertIn("### 1. PDF p. 4:", block)
        self.assertNotIn("bbox", block)
        self.assertNotIn("SRC-01", block)

    def test_unsafe_or_unprojectable_reader_locators_fail_closed(self) -> None:
        self.assertEqual(
            MODULE.reader_facing_locator(
                "PDF p. 18, bbox 1,2,3,4, block SRC-01-PDF-B0247",
                "test locator",
            ),
            "PDF p. 18",
        )
        for readable in (
            "Block bootstrap discussion",
            "block model paragraph",
            "Equation block following Proposition 2",
            "Section 3, block 2",
            "Section 3.1, household block: equations (3) to (5)",
            "Method=OLS results",
        ):
            with self.subTest(readable=readable):
                self.assertEqual(
                    MODULE.reader_facing_locator(readable, "test locator"),
                    readable,
                )
        with self.assertRaisesRegex(ValueError, "provide reader_locator"):
            MODULE.reader_facing_locator(
                "block SRC-01-PDF-B0247",
                "test locator",
            )
        with self.assertRaisesRegex(ValueError, "provide reader_locator"):
            MODULE.reader_facing_locator("block id=PDF-B0247", "test locator")
        with self.assertRaisesRegex(ValueError, "contains internal source provenance"):
            MODULE.reader_facing_locator(
                "Section 3",
                "test locator",
                "anchor_id=ANC-99",
            )

        for leaked in (
            "Location block=ABC123",
            "Location block: ABC123",
            "Location block id=ABC123",
            "Location block: SRC-01-PDF-B0012",
            "PDF-B0012; page=3; method=other",
            "a note; page=3",
            "Location SHA256: " + "a" * 64,
            "Location extraction_method=pdf_text_layer",
        ):
            with self.subTest(leaked=leaked), self.assertRaisesRegex(
                ValueError, "exposes an internal source"
            ):
                MODULE.assert_author_facing_markdown_safe(leaked, "report.md")
        for ordinary in (
            "The main specification uses Method=OLS results.",
            "The wage-setting block: equations (3) to (5) inherits the tie.",
            "The moving-block bootstrap uses block = 4 quarters.",
            "The exogenous block: AR1 processes for productivity and spending.",
            "Treatment was randomized within block: schools in one block share a tie.",
            "> Household block: an equilibrium action is unique for any b.",
        ):
            with self.subTest(ordinary=ordinary):
                MODULE.assert_author_facing_markdown_safe(ordinary, "report.md")
        with self.assertRaisesRegex(ValueError, "under '2. Table 1: The mean': 'ANC-99' in "):
            MODULE.assert_author_facing_markdown_safe(
                "### 1. Section 2: The tie\n\nText.\n\n### 2. Table 1: The mean\n\nSee ANC-99.\n", "report.md",
            )

        writing = MODULE.load(FIXTURE / "evidence" / "writing.json")
        writing["assessment_summary"] += " Audit source ANC-99."
        with self.assertRaisesRegex(ValueError, "exposes an internal source"):
            MODULE.render_current_writing_report(
                MODULE.load(FIXTURE / "findings.json"),
                writing,
                MODULE.load(FIXTURE / "run.json"),
            )

    def test_internal_ids_beside_chinese_letters_are_found(self) -> None:
        for leaked in ("见SRC-01-PDF-B0012的数据", "依据anchor_id=ANC-01", "参见ANC-99一段"):
            with self.subTest(leaked=leaked), self.assertRaisesRegex(ValueError, "exposes an internal source"):
                MODULE.assert_author_facing_markdown_safe(leaked, "report.md")
        for leaked in ("参见EXT-01的结果", "参见NOTE-1的结果"):
            with self.subTest(leaked=leaked), self.assertRaises(ValueError):
                MODULE._author_facing_sentence(leaked, {"NOTE-1"}, "row")
        with self.assertRaisesRegex(ValueError, "internal source locator"):
            MODULE.reader_facing_locator("第三节，见SRC-01所述", "row")
        self.assertEqual(MODULE.reader_facing_locator("第三节，CHFS-2017调查", "row"), "第三节，CHFS-2017调查")

    def test_a_chinese_quotation_is_displayed_without_spaces_at_line_ends(self) -> None:
        def shown(content: str) -> str:
            return MODULE.displayed_passage({"evidence": [{"representation": "verbatim", "content": content}]})

        self.assertEqual(shown("数字金融\n显著促进创新，\nGDP上升。\n\n第二段。"), "> 数字金融显著促进创新，GDP上升。\n>\n> 第二段。")
        self.assertEqual(shown("采用 GMM\nestimator 估计"), "> 采用 GMM estimator 估计")
        self.assertEqual(shown("고용은 감소\n하였다."), "> 고용은 감소 하였다.")

    def test_sentences_around_a_chinese_quotation(self) -> None:
        self.assertEqual(MODULE._sentence("均衡行动\n是唯一的。"), "均衡行动是唯一的。")
        self.assertEqual(MODULE._sentence("The paper claims “均衡行动是唯一的。”"), "The paper claims “均衡行动是唯一的。”")
        self.assertEqual(MODULE._sentence("Replace “刻划” with “刻画”"), "Replace “刻划” with “刻画”.")
        quotation = "“行动是唯一的。边界也是。”"
        self.assertEqual(
            MODULE.split_sentences(f"The paper says {quotation} The proof does not show it."),
            [f"The paper says {quotation}", "The proof does not show it."],
        )
        self.assertEqual(MODULE.clean_join("第一行\n第二行", "Section 3"), "第一行第二行 Section 3")
        ledger = MODULE.load(FIXTURE / "findings.json")
        next(row for row in ledger["findings"] if row["id"] == "WRT-01")["title"] = f"The summary repeats {quotation}"
        report = MODULE.render_current_writing_report(
            ledger, MODULE.load(FIXTURE / "evidence" / "writing.json"), MODULE.load(FIXTURE / "run.json"),
        )
        self.assertIn(f"1. **The summary repeats {quotation}** ", report)

    def test_a_place_is_recognized_in_either_language(self) -> None:
        for text, location, expected in (
            ("表1的标准误未聚类", "表1", True), ("Table 1 reports the means", "表1", True), ("表1的标准误", "Table 1", True),
            ("表10的标准误", "表1", False), ("第三节的推导", "Section 3", True), ("Table 1.2", "Table 1", False),
        ):
            self.assertEqual(MODULE.names_location(text, location), expected, (text, location))
        self.assertEqual(MODULE.heading_location("表1：描述性统计"), "表1 — 描述性统计")
        row = {"evidence": [{"locator": {"exhibit": "表1：描述性统计"}}]}
        self.assertEqual(MODULE.comment_location(row), ["表1 — 描述性统计"])
        # The title names the place already.
        for section, title in (("第三节", "Section 3 omits a case"), ("引言", "The introduction claims more")):
            row = {"evidence": [{"locator": {"section": section}}]}
            self.assertEqual(MODULE.comment_heading(row, title), title)
            self.assertEqual(MODULE.comment_heading(row, "A case is missing"), f"{section}: A case is missing")

    def test_quick_canonical_writer_does_not_retroactively_require_addon_inventory(self) -> None:
        run = MODULE.load(FIXTURE / "run.json")
        run["mode"] = "quick"
        run.pop("requested_addons")
        report = MODULE.render_current_writing_report(
            MODULE.load(FIXTURE / "findings.json"),
            MODULE.load(FIXTURE / "evidence" / "writing.json"),
            run,
        )
        self.assertNotIn("## Journal fit and submission strategy", report)

    def test_unrequested_journal_fit_payload_fails_closed(self) -> None:
        mutations = (
            {"status": "bounded"},
            {"candidates": [{"journal": "Stale hidden candidate"}]},
            {"as_of_date": "2026-07-13"},
            {"finding_ids": ["WRT-01"]},
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "review"
                shutil.copytree(FIXTURE, target)
                writing_path = target / "evidence" / "writing.json"
                writing = json.loads(writing_path.read_text(encoding="utf-8"))
                writing["venue_fit"].update(mutation)
                writing_path.write_text(json.dumps(writing, indent=2) + "\n", encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), str(target)],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("unrequested journal_fit", result.stderr)

    def test_canonical_writing_text_cannot_inject_assessment_boundary_section(self) -> None:
        for heading in ("## Assessment Boundary", "### assessment-boundaries: internal scope"):
            with self.subTest(heading=heading), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "review"
                shutil.copytree(FIXTURE, target)
                writing_path = target / "evidence" / "writing.json"
                writing = json.loads(writing_path.read_text(encoding="utf-8"))
                writing["assessment_summary"] += f"\n\n{heading}\n\nInjected scope prose."
                writing_path.write_text(json.dumps(writing, indent=2) + "\n", encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), str(target)],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("must not create an author-facing Assessment Boundary", result.stderr)

    def test_legacy_writing_audit_preserves_its_existing_preamble(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            writing_path = target / "evidence" / "writing.json"
            writing = json.loads(writing_path.read_text(encoding="utf-8"))
            writing["schema_version"] = "0.3"
            for field in ("assessment_summary", "terminology_summary", "exhibit_summary"):
                writing.pop(field)
            writing_path.write_text(json.dumps(writing, indent=2) + "\n", encoding="utf-8")
            report_path = target / "editing-comments.md"
            report = report_path.read_text(encoding="utf-8").replace(
                "The synthetic manuscript is concise and readable.",
                "Legacy preamble prose remains immutable.",
                1,
            )
            report_path.write_text(report, encoding="utf-8")

            rendered = MODULE.render_writing_report(
                target,
                MODULE.load(target / "findings.json"),
            )
            self.assertIn("Legacy preamble prose remains immutable.", rendered)

    def test_current_full_generator_rejects_precanonical_writing_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            writing_path = target / "evidence" / "writing.json"
            writing = json.loads(writing_path.read_text(encoding="utf-8"))
            writing["schema_version"] = "0.3"
            for field in ("assessment_summary", "terminology_summary", "exhibit_summary"):
                writing.pop(field)
            writing_path.write_text(json.dumps(writing, indent=2) + "\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("requires evidence/writing.json schema_version 0.4", result.stderr)

    def test_detail_heading_has_one_title_delimiter(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        row = next(item for item in ledger["findings"] if item.get("report_channel") == "substance")
        row = json.loads(json.dumps(row))
        row["evidence"][0]["locator"]["section"] = "Section 3.4: sample exclusions"
        block = MODULE.detail_block(1, row)
        heading = block.splitlines()[0]
        self.assertIn("Section 3.4 — sample exclusions:", heading)
        self.assertEqual(heading.count(":"), 1)

    def test_comment_heading_gives_section_exhibit_and_page_once(self) -> None:
        row = copy.deepcopy(MODULE.load(FIXTURE / "findings.json")["findings"][0])
        table = "Table 1 reports mean employment above the maximum"
        cases = (
            ({"section": "5", "exhibit": "Table 3", "page": 14}, "The errors are too small",
             "Section 5, Table 3, PDF p. 14: The errors are too small"),
            ({"section": "Table 1", "exhibit": "Table 1", "page": 5}, "The means differ", "Table 1, PDF p. 5: The means differ"),
            # The title names the table already.
            ({"section": "Table 1", "exhibit": "Table 1"}, table, table),
            ({"section": "4.2", "exhibit": "Table 1"}, table, f"Section 4.2: {table}"),
            ({"section": "4.2"}, "Repeated article in Section 4.2", "Repeated article in Section 4.2"),
            ({"section": "Table 1"}, "Table 10 is cut off", "Table 1: Table 10 is cut off"),
            ({"section": "Conclusion"}, "The conclusion calls the program cheap", "The conclusion calls the program cheap"),
            # These words need not mean the section of that name.
            ({"section": "Results"}, "The results depend on trimming", "Results: The results depend on trimming"),
            ({"section": "Data", "page": 4}, "Data on wages are missing", "Data, PDF p. 4: Data on wages are missing"),
            ({"page": 7}, "The figure has no units", "PDF p. 7: The figure has no units"),
            # A page alone does not lead the heading when the package knows more.
            ({"section": "Table 1", "page": 5}, table, f"Table 1, PDF p. 5: {table}"),
            ({"exhibit": "Table 1", "page": 5}, table, f"Table 1, PDF p. 5: {table}"),
            ({"section": "Abstract", "page": 1}, "The abstract is wrong", "Abstract, PDF p. 1: The abstract is wrong"),
            ({}, "The figure has no units", "Manuscript: The figure has no units"),
            ({}, "The paper studies another rule", "Title: The paper studies another rule", ["Title", "Section 2"]),
            # Another first place need not be where the evidence sits.
            ({}, "The figure has no unit label", "Manuscript: The figure has no unit label", ["Section 2", "Title"]),
            # A label that carries ingestion data is left out when the section is enough.
            ({"section": "4.2", "exhibit": "PDF-B0012"}, "The figure has no units", "Section 4.2: The figure has no units"),
        )
        for locator, title, expected, *places in cases:
            with self.subTest(expected=expected):
                row.update(title=title, related_locations=places[0] if places else [])
                row["evidence"][0]["locator"] = locator
                self.assertEqual(MODULE.detail_block(3, row).splitlines()[0], f"### 3. {expected}")

    def test_missing_section_comes_from_the_anchor_or_its_coverage_unit(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        units = [
            {"type": "section", "label": "Section 5, Results", "anchor_ids": ["ANC-51", "ANC-52"]},
            {"type": "section", "label": "Results and scope", "anchor_ids": ["ANC-53"]},
            {"type": "table", "label": "Table 9", "anchor_ids": ["ANC-54"]},
        ]
        locators = {
            "ANC-41": "PDF p. 5, Section 4.2, paragraph 2", "ANC-42": "PDF p. 11, Appendix B, Labor",
            "ANC-43": "PDF p. 8, Sections 4 to 6", "ANC-51": "PDF p. 6, bbox 1,2,3,4, block SRC-01-PDF-B0215",
            "ANC-52": "PDF p. 7, bbox 1,2,3,4", "ANC-53": "Last paragraph", "ANC-54": "PDF p. 9, bbox 1,2,3,4",
        }
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / "evidence").mkdir()

            def heading(locator: dict, *anchors: str, units: list = units) -> str:
                (target / "evidence" / "source-manifest.json").write_text(json.dumps(
                    {"anchors": [{"id": key, "locator": value} for key, value in locators.items()]}), encoding="utf-8")
                (target / "evidence" / "coverage.json").write_text(json.dumps({"units": units}), encoding="utf-8")
                row = copy.deepcopy(ledger["findings"][0])
                row.update(title="The mean exceeds the maximum in Table 1", related_locations=[])
                row["evidence"][0].update(
                    locator=locator, **({"anchor_id": anchors[0]} if len(anchors) == 1 else
                                        {"anchor_id": None, "anchor_ids": list(anchors)}),
                )
                located = MODULE.with_sections(target, {"findings": [row]})["findings"][0]
                self.assertEqual(row["evidence"][0]["locator"], locator)
                return MODULE.comment_heading(located, row["title"]).split(": ", 1)[0]

            for locator, anchors, expected in (
                ({"page": 5, "exhibit": "Table 1"}, ["ANC-51", "ANC-41"], "Section 4.2, PDF p. 5"),
                ({"page": 11}, ["ANC-42"], "Appendix B, PDF p. 11"),
                ({"page": 6}, ["ANC-51"], "Section 5, PDF p. 6"),
                ({"page": None}, ["ANC-53"], "Results and scope"),
                # The package does not know the section, or it belongs to another page.
                ({"page": 8}, ["ANC-43"], "PDF p. 8"),
                ({"page": 9}, ["ANC-54"], "PDF p. 9"),
                ({"page": 9, "exhibit": "Table 1"}, ["ANC-54", "ANC-41"], "Table 1, PDF p. 9"),
                # The reviewer's own section stays.
                ({"section": "6", "page": 5}, ["ANC-41"], "Section 6, PDF p. 5"),
            ):
                with self.subTest(locator=locator, anchors=anchors):
                    self.assertEqual(heading(locator, *anchors), expected)
            whole = [{"type": "section", "label": "Complete manuscript", "anchor_ids": ["ANC-51"]}]
            self.assertEqual(heading({"page": 6}, "ANC-51", units=whole), "PDF p. 6")

    def test_heading_falls_back_to_the_page_before_the_file(self) -> None:
        # Text of an ingested PDF often has a page and a file but no section.
        ledger = MODULE.load(FIXTURE / "findings.json")
        row = json.loads(json.dumps(ledger["findings"][0]))
        locator = {key: None for key in row["evidence"][0]["locator"]}
        row["evidence"][0]["locator"] = {**locator, "page": 12, "file": "evidence/source/original.pdf"}
        self.assertIn(" PDF p. 12: ", MODULE.detail_block(1, row).splitlines()[0])

    def test_reviewer_observation_renders_without_internal_label_or_quote(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        row = json.loads(json.dumps(ledger["findings"][0]))
        row["evidence"][0]["representation"] = "reviewer_observation"
        row["evidence"][0]["content"] = "[Reviewer observation] The displayed values diverge."
        block = MODULE.detail_block(1, row)
        self.assertNotIn("[Reviewer observation]", block)
        self.assertIn("**Relevant text**:\nThe displayed values diverge.\n\n**Concern**:", block)
        self.assertNotIn("> The displayed values diverge.", block)

    def test_bare_numeric_locator_is_labeled_as_a_section(self) -> None:
        self.assertEqual(MODULE.heading_location("3.1"), "Section 3.1")

    def test_quick_review_without_writing_report_needs_no_preamble(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            run_path = target / "run.json"
            run = json.loads(run_path.read_text(encoding="utf-8"))
            run["mode"] = "quick"
            run_path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
            ledger_path = target / "findings.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger["findings"] = [row for row in ledger["findings"] if row.get("report_channel") != "writing"]
            ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
            (target / "editing-comments.md").unlink()
            result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((target / "editing-comments.md").exists())
            landing = (target / "README.md").read_text(encoding="utf-8")
            self.assertNotIn("[Editing comments](editing-comments.md)", landing)
            self.assertIn(
                "**Inventory:** 1 substantive comment and 1 principal publication concern. "
                "This review did not check the writing.\n", landing,
            )
            self.assertNotIn("0 editing comments", landing)
            report = (target / "report.md").read_text(encoding="utf-8")
            self.assertNotIn("editing comments", report.lower())
            self.assertNotIn("The companion editing comments contains", report)

    def test_malformed_fix_fails_cleanly_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            ledger_path = target / "findings.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger["findings"][0]["fix"] = None
            ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("structured fix object", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_malformed_evidence_fails_cleanly_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            ledger_path = target / "findings.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger["findings"][0]["evidence"] = [None]
            ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("evidence object", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_empty_evidence_fails_with_finding_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            ledger_path = target / "findings.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger["findings"][0]["evidence"] = []
            ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("finding LOGIC-01.evidence", result.stderr)
            self.assertIn("at least one evidence object", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_missing_posture_fails_with_synthesis_field_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            path = target / "synthesis.json"
            synthesis = json.loads(path.read_text(encoding="utf-8"))
            synthesis.pop("review_posture")
            path.write_text(json.dumps(synthesis, indent=2) + "\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("synthesis.json.review_posture must be a non-empty string", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    @staticmethod
    def write_other_major_variant(target: Path) -> None:
        """Turn the fixture's one principal concern into an other-major issue."""

        shutil.copytree(FIXTURE, target)

        def update(name: str, change) -> None:
            path = target / name
            payload = json.loads(path.read_text(encoding="utf-8"))
            change(payload)
            path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

        def demote(ledger: dict) -> None:
            row = next(item for item in ledger["findings"] if item["id"] == "LOGIC-01")
            row.update({"severity": "major", "decision_role": "posture_material", "essential": False})

        def move(synthesis: dict) -> None:
            synthesis["principal_concerns"] = []
            synthesis["other_major_finding_ids"] = ["LOGIC-01"]
            synthesis["support_mappings"] = [
                row for row in synthesis["support_mappings"] if row["target_id"] != "PC-01"
            ]

        update("findings.json", demote)
        update("synthesis.json", move)
        update("run.json", lambda run: run["counts"].update({"critical": 0, "major": 1, "essential": 0}))

    def test_other_major_issue_is_linked_without_a_visible_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            self.write_other_major_variant(target)
            report = MODULE.render_report(
                MODULE.load(target / "findings.json"), MODULE.load(target / "synthesis.json")
            )
        section = report.split("## Other major issues", 1)[1].split("\n## ", 1)[0]
        # Review Desk only turns a marker that has its own line into a button.
        self.assertRegex(section, r"(?m)^- \*\*.+\n\n<!-- linked_finding_ids: LOGIC-01 -->$")
        self.assertNotIn("LOGIC-01", re.sub(r"<!--.*?-->", "", section))

    def test_other_major_issue_gives_only_the_number_and_title_of_its_comment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            self.write_other_major_variant(target)
            ledger = MODULE.load(target / "findings.json")
            report = MODULE.render_report(ledger, MODULE.load(target / "synthesis.json"))
        row = next(item for item in ledger["findings"] if item["id"] == "LOGIC-01")
        section = report.split("## Other major issues", 1)[1].split("\n## ", 1)[0]
        self.assertTrue(section.startswith(f"\n\n- **Comment 1:** {row['title']}.\n\n<!--"), section)
        # The comment states the issue, so the opening does not copy it. After a
        # title that names a defect, what the repair achieves would read as its effect.
        self.assertNotIn(row["fix"]["publishability"], section)
        self.assertNotIn(row["issue"], section)
        self.assertNotIn(row["why_it_matters"], section)

    def test_review_with_an_other_major_issue_finalizes(self) -> None:
        # Issue #46: the generator omitted the ID that the validator requires,
        # so no full review with an other-major finding could be finalized.
        finalizer = ROOT / "econ-review" / "scripts" / "finalize_review.py"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            self.write_other_major_variant(target)
            for arguments in ([], ["--check"]):
                result = subprocess.run(
                    [sys.executable, str(finalizer), str(target), "--renderer", "reportlab", *arguments],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_opening_reaches_every_major_comment(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        row = next(item for item in ledger["findings"] if item["id"] == "LOGIC-01")
        ledger["findings"] += [
            {**row, "id": "NUM-01", "severity": "major", "decision_role": "revision_value", "essential": False,
             "title": "The abstract reports ten times the estimate",
             "issue": "The abstract says 34 percent and Table 2 says 3.4 percent"},
            {**row, "id": "SCOPE-01", "severity": "minor", "decision_role": "revision_value", "essential": False,
             "title": "One number in the text is rounded", "issue": "The text rounds 0.24 to 0.3."},
        ]
        report = MODULE.render_report(ledger, synthesis)
        section = report.split("## Other major issues", 1)[1].split("\n## ", 1)[0]
        # No finding was called an important issue for the assessment, but the
        # wrong number in the abstract must still be reachable from the opening.
        self.assertIn("No other issue is likely to change the overall assessment.", section)
        self.assertIn(
            "These major comments still need a response:\n\n"
            "- **Comment 2:** The abstract reports ten times the estimate.\n\n"
            "<!-- linked_finding_ids: NUM-01 -->",
            section,
        )
        self.assertNotIn("rounded", section)
        # The list points to the comment. It does not copy its Concern.
        self.assertNotIn(row["why_it_matters"], section)
        landing = MODULE.render_landing_page(
            FIXTURE, ledger, synthesis, MODULE.load(FIXTURE / "run.json"), include_writing=True,
        )
        self.assertIn("The referee report also lists 1 other major issue.", landing)

    def test_repairs_of_the_principal_concerns_are_summed_up_once(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        concern = synthesis["principal_concerns"][0]

        def variant(posture: str, *repairs: str) -> dict:
            return {**synthesis, "review_posture": posture, "principal_concerns": [
                {**concern, "id": f"PC-0{index}", "repairability": repair, "upgrade_condition": "Publish the score"}
                for index, repair in enumerate(repairs, start=1)
            ]}

        draft = variant("not_assessed", "additional_analysis", "claim_narrowing", "additional_analysis")
        summary = "Issues 1 and 3 need new analysis. The claims can be narrowed to meet issue 2."
        # Here no comment behind the issues has to be settled before a claim is reworded.
        ledger["findings"][0].update(severity="major", repairability="claim_narrowing")
        ledger["findings"][0]["fix"]["strategy"] = "narrow_claim"
        report = MODULE.render_report(ledger, draft)
        self.assertIn(f"## Issues that could prevent publication\n\n{summary}\n\n### 1. ", report)
        self.assertEqual(report.count("the result may change"), 1)
        # The repair follows the reasons as an instruction, without a lead-in that does not fit it.
        self.assertEqual(report.count(f"{concern['rationale']}\n\nPublish the score. See Comment 1."), 3)
        self.assertNotIn("What would change the assessment", report)
        landing = MODULE.render_landing_page(FIXTURE, ledger, draft, MODULE.load(FIXTURE / "run.json"), True)
        self.assertEqual(landing.count(summary), 1)
        self.assertIn("Work through the [revision plan](fix-plan.md) in the order given.", landing)
        # The verdict has already said what a single concern takes.
        self.assertEqual(MODULE.repair_summary(ledger, variant("not_assessed", "redesign")), "")
        self.assertEqual(MODULE.repair_summary(ledger, variant("reject", "redesign")), "Issue 1 needs a different design.")
        with self.assertRaisesRegex(ValueError, r"principal_concerns\[0\]\.repairability has unsupported value"):
            MODULE.repair_summary(ledger, variant("reject", "someday"))

    def test_repair_summary_promises_neither_a_result_nor_that_wording_is_enough(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        row = ledger["findings"][0]
        ledger["findings"] = [
            {**row, "id": f"LOGIC-0{rank}", "importance_rank": rank, "severity": severity, "repairability": repairability,
             "decision_role": "posture_material", "fix": {**row["fix"], "strategy": strategy, "dependencies": []}}
            for rank, (severity, repairability, strategy) in enumerate((
                ("major", "claim_narrowing", "narrow_claim"),
                ("major", "additional_analysis", "add_analysis"),
                ("major", "within_current_design", "correct_error"),
                ("minor", "within_current_design", "correct_error"),
            ), start=1)
        ]

        def summary(*concerns: tuple[str, list[str]]) -> str:
            return MODULE.repair_summary(ledger, {"review_posture": "reject", "principal_concerns": [
                {"repairability": repairability, "finding_ids": ids} for repairability, ids in concerns
            ]})

        self.assertEqual(summary(("claim_narrowing", ["LOGIC-01"])), "The claims can be narrowed to meet issue 1.")
        # Comment 2 comes before any new wording. The author learns that, and no issue is passed over.
        self.assertEqual(
            summary(("claim_narrowing", ["LOGIC-02", "LOGIC-01"]), ("claim_narrowing", ["LOGIC-01"])),
            "The claims can be narrowed to meet issue 2. For issue 1, settle Comment 2 before you narrow the claim.",
        )
        corrected = "Issue 1 can be corrected with the data or model in hand"
        self.assertEqual(
            summary(("within_current_design", ["LOGIC-03"])), f"{corrected}, but the conclusion may have to change.",
        )
        self.assertEqual(summary(("within_current_design", ["LOGIC-04"])), f"{corrected}.")

    def test_missing_recommendation_says_why_beside_it(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        run = MODULE.load(FIXTURE / "run.json")
        reason = "Not assessed, because no target journal was named\n"
        self.assertIn(f"**Recommendation**: {reason}", MODULE.render_report(ledger, synthesis, run=run))
        self.assertIn(
            f"**Recommendation:** {reason}", MODULE.render_landing_page(FIXTURE, ledger, synthesis, run, True),
        )
        for target, posture, expected in (
            ({"venue": "Journal of Examples", "tier": None}, "not_assessed", "Not assessed"),
            ({"venue": None, "tier": "leading-field"}, "not_assessed", "Not assessed"),
            ({"venue": None, "tier": "unspecified"}, "reject", "Reject"),
        ):
            with self.subTest(target=target, posture=posture):
                self.assertEqual(MODULE.recommendation(posture, {"target": target}), expected)

    def test_principal_concern_ends_with_its_comment_numbers(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        row = next(item for item in ledger["findings"] if item["id"] == "LOGIC-01")
        ledger["findings"] += [{**row, "id": "LOGIC-02"}, {**row, "id": "LOGIC-03"}]
        for ids, expected in (
            (["LOGIC-01"], "See Comment 1."),
            (["LOGIC-03", "LOGIC-01"], "See Comments 1 and 3."),
            (["LOGIC-02", "LOGIC-03", "LOGIC-01"], "See Comments 1, 2 and 3."),
        ):
            with self.subTest(ids=ids):
                synthesis["principal_concerns"][0]["finding_ids"] = ids
                report = MODULE.render_report(ledger, synthesis)
                concern = report.split("### 1. ", 1)[1].split("\n## ", 1)[0].rstrip()
                self.assertTrue(concern.endswith(expected), concern[-80:])

    def test_comments_that_can_change_the_results_are_settled_first(self) -> None:
        base = MODULE.load(FIXTURE / "findings.json")["findings"][0]

        def order(*rows: tuple, principal: tuple[int, ...] = (), basis: str = "claim_exceeds_evidence") -> str:
            findings = []
            for rank, (severity, repairability, strategy, *dependencies) in enumerate(rows, start=1):
                findings.append({
                    **base, "id": f"LOGIC-0{rank}", "importance_rank": rank, "severity": severity,
                    "decision_role": "posture_material", "repairability": repairability,
                    "fix": {**base["fix"], "strategy": strategy, "dependencies": dependencies},
                    "critique_basis": basis if rank == 1 else "claim_exceeds_evidence",
                })
            concerns = [{"finding_ids": [f"LOGIC-0{rank}"]} for rank in principal]
            return MODULE.order_of_work({"findings": findings}, {"principal_concerns": concerns})

        wording = ("major", "claim_narrowing", "narrow_claim")
        error = ("major", "within_current_design", "correct_error")
        analysis = ("major", "additional_analysis", "add_analysis")
        self.assertEqual(order(wording, error), "")
        self.assertEqual(order(wording, analysis), "Comment 2")
        self.assertEqual(order(("critical", "within_current_design", "clarify_or_disclose"), wording), "Comment 1")
        self.assertEqual(order(("critical", "claim_narrowing", "narrow_claim"), error), "")
        # The correction of a number that carries a principal concern can change the result.
        self.assertEqual(order(wording, error, principal=(1, 2)), "Comment 2")
        self.assertEqual(order(wording, ("minor", *error[1:]), principal=(1, 2)), "")
        # Another major comment waits for the first one.
        self.assertEqual(order(error, (*wording, "LOGIC-01")), "Comment 1")
        self.assertEqual(order(error, ("minor", *wording[1:], "LOGIC-01")), "")
        self.assertEqual(order(error, wording, (*analysis, "LOGIC-01")), "Comments 1 and 3")
        # A small contribution changes no result, unless another major comment waits for that one.
        small = ("major", "no_clear_fix", "other")
        self.assertEqual(order(small, wording, principal=(1,)), "Comment 1")
        self.assertEqual(order(small, wording, principal=(1,), basis="contribution_or_positioning"), "")
        self.assertEqual(order(small, (*wording, "LOGIC-01"), basis="contribution_or_positioning"), "Comment 1")
        # New analysis can change the results, also when it is meant to enlarge the contribution.
        self.assertEqual(order(analysis, wording, basis="contribution_or_positioning"), "Comment 1")
        # With nothing left over, there is no order to give.
        self.assertEqual(order(analysis, analysis), "")

    def test_opening_names_what_to_settle_first_and_nothing_as_short_to_fix(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        row = ledger["findings"][0]
        ledger["findings"].append({
            **row, "id": "NUM-01", "severity": "major", "decision_role": "revision_value", "essential": False,
            "fix": {**row["fix"], "effort": "minutes"},
        })
        report = MODULE.render_report(ledger, synthesis)
        self.assertIn(
            "\n\nBefore you reword a number or a claim, settle Comment 1, because that work can change the results."
            "\n\n## Issues that could prevent publication\n", report,
        )
        self.assertNotIn("short to fix", report)

    def test_review_without_a_venue_leads_with_a_technical_verdict(self) -> None:
        ledger = MODULE.load(FIXTURE / "findings.json")
        synthesis = MODULE.load(FIXTURE / "synthesis.json")
        concern = synthesis["principal_concerns"][0]

        # A comment whose repair is only to narrow the claim.
        ledger["findings"].append({
            **ledger["findings"][0], "id": "SCOPE-01", "severity": "major", "repairability": "claim_narrowing",
            "fix": {**ledger["findings"][0]["fix"], "strategy": "narrow_claim"},
        })

        def lead(*changes: dict, posture: str = "not_assessed") -> str:
            draft = {
                **synthesis, "review_posture": posture,
                "principal_concerns": [{**concern, **change} for change in changes],
            }
            section = MODULE.render_report(ledger, draft).split("## Recommendation and main grounds\n\n", 1)[1]
            return section.split("\n\n", 1)[0]

        analysis = {"repairability": "additional_analysis"}
        narrowing = {"repairability": "claim_narrowing", "finding_ids": ["SCOPE-01"]}
        corrected = "can be corrected with the data or model in hand, but the conclusion may have to change."
        cases = (
            ((narrowing,), "The main claim is not yet supported. The claim can be narrowed to meet the main concern."),
            # New wording is not enough when a comment behind the concern can change the result.
            (({"repairability": "claim_narrowing"},),
             "The main claim is not yet supported. The paper must narrow its claim, and the result may change."),
            ((concern,), f"The main claim is not yet supported. The main concern {corrected}"),
            # The heaviest repair decides, and a claim that must be narrowed is named beside it.
            ((concern, analysis),
             "The main claim is not yet supported. The paper needs new analysis, not only rewording, "
             "and the result may change."),
            ((narrowing, analysis),
             "The main claim is not yet supported. The paper must narrow its claim and also needs new analysis, "
             "and the result may change."),
            ((narrowing, concern, concern),
             f"The main claim is not yet supported. The paper must narrow its claim. The other main concerns {corrected}"),
            ((narrowing, {"repairability": "no_clear_fix"}),
             "The main claim is not yet supported. The paper must narrow its claim. "
             "There is no clear way to fix the other main concern in the present paper."),
            ((narrowing, {"repairability": "new_evidence"}),
             "The main claim is not yet supported. The paper needs new evidence or a narrower claim."),
            (({**analysis, "upgrade_condition": "The transition, solved again with interest, shows lower debt."},),
             "The main claim is not yet supported. The paper needs a new solution of its model, "
             "not only rewording, and the result may change."),
            (({"decision_effect": "posture_material", "repairability": "new_evidence"},),
             "The main claim is not yet fully supported. The paper needs new evidence or a narrower claim."),
        )
        for changes, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(lead(*changes), expected)
        # A comment on the contribution says nothing against the main claim.
        ledger["findings"].append({
            **ledger["findings"][0], "id": "CONTRIB-01", "severity": "major",
            "critique_basis": "contribution_or_positioning", "repairability": "no_clear_fix",
        })
        small = {"finding_ids": ["CONTRIB-01"], "repairability": "no_clear_fix"}
        reworded = {**small, "repairability": "within_current_design"}
        sound = "The main concern is what the paper adds, not whether its results hold."
        doubt = {"decision_effect": "posture_material"}
        for changes, others, expected in (
            ((small,), [], f"{sound} There is no clear way to fix the main concern in the present paper."),
            ((reworded,), [], f"{sound} The main concern can be corrected with the data or model in hand."),
            ((small, small), [], "The main concerns are about what the paper adds, not whether its results hold. "
             "There is no clear way to fix the main concerns in the present paper."),
            # A comment on the results still counts, beside that concern or among the other major comments.
            ((small, doubt), [], "The main claim is not yet fully supported. "
             "There is no clear way to fix the main concern in the present paper."),
            ((small,), ["SCOPE-01"], "The main claim is not yet fully supported. "
             "There is no clear way to fix the main concern in the present paper."),
            ((small, concern), [], "The main claim is not yet supported. "
             "There is no clear way to fix the main concerns in the present paper."),
        ):
            with self.subTest(expected=expected, others=others):
                synthesis["other_major_finding_ids"] = others
                self.assertEqual(lead(*changes), expected)
        # A review without any comment does not speak of comments.
        self.assertEqual(
            MODULE.technical_verdict(
                {**ledger, "findings": []},
                {**synthesis, "principal_concerns": [], "other_major_finding_ids": []},
            ),
            ("Nothing in this review overturns the main claim.", ""),
        )
        # With a recommendation, the recommendation leads.
        self.assertEqual(lead(concern, posture="weak_r_and_r"), "**Recommendation**: Weak R&R")

    def test_unknown_other_major_finding_fails_with_reference_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            shutil.copytree(FIXTURE, target)
            path = target / "synthesis.json"
            synthesis = json.loads(path.read_text(encoding="utf-8"))
            synthesis["other_major_finding_ids"] = ["UNKNOWN-99"]
            path.write_text(json.dumps(synthesis, indent=2) + "\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("synthesis.json.other_major_finding_ids references unknown finding UNKNOWN-99", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
