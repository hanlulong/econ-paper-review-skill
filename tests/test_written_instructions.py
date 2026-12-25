#!/usr/bin/env python3
"""The written instructions and example packages must match the code."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "econ-review"
SCRIPTS = SKILL / "scripts"
ASSETS = SKILL / "assets"
EXAMPLES = ASSETS / "examples"
CONTRACTS = SKILL / "references" / "output-contracts.md"
sys.path.insert(0, str(SCRIPTS))

GENERATED = {
    "README.md", "report.md", "editing-comments.md", "fix-plan.md", "paper-review.pdf",
    "review-manifest.json", "finalization.json", "evidence/sources.md",
    "evidence/verification.md", "evidence/coverage.md", "evidence/round-reconciliation.md",
    "evidence/pdf-render-profile.json",
}


def instructions() -> dict[str, str]:
    paths = [SKILL / "SKILL.md", ROOT / "docs" / "DEVELOPMENT.md"]
    paths += sorted((SKILL / "references").rglob("*.md")) + sorted((SKILL / "skills").rglob("*.md"))
    return {path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8") for path in paths}


def section(text: str, heading: str) -> str:
    return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def schema(name: str) -> dict:
    return json.loads((ASSETS / f"{name}.schema.json").read_text(encoding="utf-8"))


def enum(name: str, *path: str) -> set[str]:
    node = schema(name)
    for key in path:
        node = node[key]
    return {value for value in node["enum"] if value is not None}


class WrittenCommandTests(unittest.TestCase):
    def test_commands_use_the_package_folder(self) -> None:
        for name, text in instructions().items():
            with self.subTest(name):
                self.assertNotIn("review/evidence/", text)
                self.assertNotRegex(text, r"\bingest \S+ review\s")

    def test_skill_commands_use_the_managed_interpreter(self) -> None:
        for name, text in instructions().items():
            with self.subTest(name):
                self.assertNotIn('python3 "$SKILL_ROOT', text)
                self.assertNotIn("python3 -m pip install", text)

    def test_every_script_named_in_the_instructions_exists(self) -> None:
        for name, text in instructions().items():
            for script in set(re.findall(r"(?:SKILL_ROOT|`|econ-review)/?scripts/([a-z_]+\.py)", text)):
                with self.subTest(name, script=script):
                    self.assertTrue(
                        (SCRIPTS / script).is_file() or (ROOT / "scripts" / script).is_file()
                    )

    def test_skill_entry_stays_short(self) -> None:
        # Every session loads this file. An addition needs a cut elsewhere.
        self.assertLessEqual(len((SKILL / "SKILL.md").read_bytes()), 25_694)


class WrittenValueTests(unittest.TestCase):
    def test_values_named_in_the_instructions_are_accepted(self) -> None:
        screening = ("$defs", "candidateScreening", "properties")
        cases = (
            ("literature-frontier.md", "- `disposition`:", 7,
             enum("external-sources", *screening, "disposition")),
            ("red-lines.md", "- `inconclusive_from_text`:", 1,
             enum("findings", "$defs", "finding", "properties", "support_state")),
            ("reader-claim-audit.md", "Mark `clear_and_convincing`", 2,
             enum("claims", "properties", "reader_map", "items", "properties", "status")),
        )
        for file, start, count, allowed in cases:
            with self.subTest(file):
                text = (SKILL / "references" / file).read_text(encoding="utf-8")
                line = next(row for row in text.splitlines() if row.startswith(start))
                named = [value for value in re.findall(r"`([a-z_]+)`", line) if value != "disposition"]
                self.assertEqual([], sorted(set(named[:count]) - allowed))
        everything = "\n".join(instructions().values())
        for value in ("not-confirmed-by-user", "`not_close`", "Mark `clear` "):
            self.assertNotIn(value, everything)

    def test_coverage_dimensions_are_written_down(self) -> None:
        coverage = json.loads(
            (ROOT / "tests/fixtures/valid-review/evidence/coverage.json").read_text(encoding="utf-8")
        )
        used = {row["id"] for row in coverage["dimensions"]}
        rules = section(CONTRACTS.read_text(encoding="utf-8"), "Rules that join the files")
        named = set(re.findall(r"`([a-z]+(?:-[a-z]+)+)`", rules.split("**Coverage and candidates**", 1)[1]))
        self.assertEqual(set(), named - used)
        validator = (SCRIPTS / "validate_review.py").read_text(encoding="utf-8")
        block = validator.split("required_universal_dimensions = {", 1)[1].split("}", 1)[0]
        self.assertEqual(set(), set(re.findall(r'"([a-z-]+)"', block)) - named)

    def test_the_run_order_names_real_stages(self) -> None:
        stages = schema("run")["properties"]["stage_status"]["required"]
        text = (SKILL / "references" / "workflow.md").read_text(encoding="utf-8")
        for stage in stages:
            self.assertIn(f"`{stage}`", section(text, "Stage state"))


class ExamplePackageTests(unittest.TestCase):
    def package_files(self, mode: str) -> set[str]:
        root = EXAMPLES / mode
        return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}

    def test_the_file_table_matches_the_examples(self) -> None:
        text = section(CONTRACTS.read_text(encoding="utf-8"), "Files to write by hand")
        listed: dict[str, set[str]] = {"quick": set(), "full": set()}
        for line in text.splitlines():
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) != 4 or cells[0] in {"File", "---"}:
                continue
            names = re.findall(r"`([^`]+)`", cells[0])
            names = [names[0], *(f"evidence/{name}" for name in names[1:])]
            for mode, cell in zip(("quick", "full"), cells[1:3]):
                if cell != "no":
                    listed[mode].update(names)
        support = ("evidence/external/", "evidence/computations/")
        for mode in listed:
            with self.subTest(mode):
                files = {name for name in self.package_files(mode) if not name.startswith(support)}
                self.assertEqual(listed[mode], files)
        for name in GENERATED:
            self.assertIn(f"`{name}`", text)

    def test_example_files_match_their_schemas(self) -> None:
        for mode in ("quick", "full"):
            for name in sorted(self.package_files(mode)):
                kind = Path(name).stem
                # A quick claims file holds claim families only; its schema describes the full file.
                if not name.endswith(".json") or "/computations/" in name or (mode, kind) == ("quick", "claims"):
                    continue
                with self.subTest(mode, file=name):
                    value = json.loads((EXAMPLES / mode / name).read_text(encoding="utf-8"))
                    errors = [error.message for error in Draft202012Validator(schema(kind)).iter_errors(value)]
                    self.assertEqual([], errors)

    def test_exhibit_rows_match_their_schemas(self) -> None:
        rows = json.loads((EXAMPLES / "exhibit-rows.json").read_text(encoding="utf-8"))
        for kind, row in (("figures", "figure_row"), ("tables", "table_row")):
            value = json.loads((EXAMPLES / "full/evidence" / f"{kind}.json").read_text(encoding="utf-8"))
            value.update({kind: [rows[row]], f"no_{kind}_confirmed": False})
            errors = [error.message for error in Draft202012Validator(schema(kind)).iter_errors(value)]
            self.assertEqual([], errors)

    def test_round_example_matches_its_schema(self) -> None:
        value = json.loads((EXAMPLES / "round-reconciliation.json").read_text(encoding="utf-8"))
        errors = [error.message for error in Draft202012Validator(schema("round-reconciliation")).iter_errors(value)]
        self.assertEqual([], errors)
        self.assertEqual({"unchanged", "user_excluded"}, {row["outcome"] for row in value["records"]})

    def test_examples_can_be_finalized(self) -> None:
        for mode in ("quick", "full"):
            with self.subTest(mode), tempfile.TemporaryDirectory() as tmp:
                package = Path(tmp) / "review" / "supporting"
                shutil.copytree(EXAMPLES / mode, package)
                self.assertEqual(set(), GENERATED & self.package_files(mode))
                helpers = ["generate_verification.py", "generate_sources.py"]
                if mode == "full":
                    helpers.append("generate_coverage.py")
                for script in helpers:
                    subprocess.run([sys.executable, str(SCRIPTS / script), str(package)], check=True, capture_output=True)
                result = subprocess.run(
                    [sys.executable, str(SCRIPTS / "finalize_review.py"), str(package), "--renderer", "reportlab"],
                    capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                run = json.loads((package / "run.json").read_text(encoding="utf-8"))
                self.assertEqual("complete", run["status"])
                self.assertTrue((package.parent / "paper-review.pdf").is_file())

    def test_other_major_findings_follow_the_role_and_not_the_severity(self) -> None:
        rules = section(CONTRACTS.read_text(encoding="utf-8"), "Rules that join the files")
        self.assertIn("lists exactly the `posture_material` findings", rules)
        for listed, message in (([], None), (["LOGIC-01"], "invalid other major findings: LOGIC-01")):
            with self.subTest(listed=listed), tempfile.TemporaryDirectory() as tmp:
                package = Path(tmp) / "review" / "supporting"
                shutil.copytree(EXAMPLES / "quick", package)
                findings = json.loads((package / "findings.json").read_text(encoding="utf-8"))
                self.assertEqual("major", findings["findings"][0]["severity"])
                findings["findings"][0]["decision_role"] = "revision_value"
                synthesis = json.loads((package / "synthesis.json").read_text(encoding="utf-8"))
                synthesis.update(principal_concerns=[], other_major_finding_ids=listed)
                synthesis["support_mappings"] = [
                    row for row in synthesis["support_mappings"]
                    if not row["target_type"].startswith("principal")
                ]
                for name, value in (("findings.json", findings), ("synthesis.json", synthesis)):
                    (package / name).write_text(json.dumps(value), encoding="utf-8")
                for script in ("generate_verification.py", "generate_sources.py"):
                    subprocess.run([sys.executable, str(SCRIPTS / script), str(package)], check=True, capture_output=True)
                result = subprocess.run(
                    [sys.executable, str(SCRIPTS / "finalize_review.py"), "--preflight", str(package)],
                    capture_output=True, text=True, encoding="utf-8",
                )
                output = result.stdout + result.stderr
                self.assertEqual(message is None, result.returncode == 0, output)
                self.assertIn(message or "preflight passed", output)

    def test_the_full_example_claims_only_what_was_checked(self) -> None:
        # The manuscript is a Markdown file with no date, so it has no rendered pages.
        writing = json.loads((EXAMPLES / "full/evidence/writing.json").read_text(encoding="utf-8"))
        self.assertFalse(writing["scope"]["render_checked"])
        self.assertNotIn("verified_render", json.dumps(writing))
        sources = json.loads((EXAMPLES / "full/evidence/external-sources.json").read_text(encoding="utf-8"))
        self.assertEqual("estimated", sources["frontier_audit"]["manuscript_literature_cutoff"]["status"])

    def test_the_worked_comment_is_the_example_finding(self) -> None:
        finding = json.loads((EXAMPLES / "full/findings.json").read_text(encoding="utf-8"))["findings"][0]
        text = (SKILL / "references" / "comment-style.md").read_text(encoding="utf-8")
        for value in (
            finding["issue"], finding["why_it_matters"], finding["reader_effect"],
            finding["evidence_boundary"], finding["minimum_repair"], finding["fix"]["how"],
        ):
            self.assertIn(value, text)


class IngestionGuidanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        spec = importlib.util.spec_from_file_location("pdf_ingestion", SCRIPTS / "pdf_ingestion.py")
        assert spec and spec.loader
        cls.module = importlib.util.module_from_spec(spec)
        sys.modules["pdf_ingestion"] = cls.module
        spec.loader.exec_module(cls.module)

    def test_ingest_refuses_the_reader_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review = Path(tmp).resolve() / "review"
            (review / "supporting").mkdir(parents=True)
            pdf = Path(tmp) / "paper.pdf"
            pdf.write_bytes(b"%PDF-1.7\n")
            args = self.module.parser().parse_args(
                ["ingest", str(pdf), str(review), "--review-id", "R-1", "--source-id", "SRC-01"]
            )
            with mock.patch.object(self.module, "command_path", return_value="tool"), \
                    self.assertRaisesRegex(self.module.IngestionError, "supporting as the review folder"):
                self.module.ingest(args)
            self.assertEqual(["supporting"], [path.name for path in review.iterdir()])
            self.module.require_package_folder(review / "supporting")

    def test_a_missing_package_names_the_interpreter_to_use(self) -> None:
        # -S leaves out site-packages, as when a system Python is used by mistake.
        result = subprocess.run(
            [sys.executable, "-S", str(SCRIPTS / "pdf_ingestion.py"), "doctor"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(0, result.returncode)
        self.assertIn("defusedxml is not installed", result.stderr)
        self.assertIn("REVIEW_PYTHON", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
