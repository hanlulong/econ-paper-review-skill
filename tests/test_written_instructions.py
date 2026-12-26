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
from contextlib import contextmanager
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

from east_asian import HANGUL, one_width, place_in_english  # noqa: E402
from generate_fix_plan import bucket  # noqa: E402
from generate_reports import technical_verdict  # noqa: E402
from query_source import absence_term_pattern  # noqa: E402
from stat_recompute import recompute  # noqa: E402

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


def reference(name: str) -> str:
    return (SKILL / "references" / name).read_text(encoding="utf-8")


def backticked(text: str) -> list[str]:
    return re.findall(r"`([^`\n]+)`", text)


def property_names(node: object) -> set[str]:
    names: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"properties", "$defs"} and isinstance(value, dict):
                names |= set(value)
            names |= property_names(value)
    elif isinstance(node, list):
        for value in node:
            names |= property_names(value)
    return names


@contextmanager
def example(mode: str):
    """A copy of an example package that a test may change."""
    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp) / "review" / "supporting"
        shutil.copytree(EXAMPLES / mode, package)
        yield package


@contextmanager
def edited(package: Path, name: str):
    value = json.loads((package / name).read_text(encoding="utf-8"))
    yield value
    (package / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def run_script(script: str, *arguments: object) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *map(str, arguments)],
        capture_output=True, text=True, encoding="utf-8",
    )
    return result.returncode, result.stdout + result.stderr


def preflight(package: Path) -> tuple[int, str]:
    return run_script("finalize_review.py", "--preflight", package, "--renderer", "reportlab")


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

    def test_the_timing_commands_can_be_run_as_written(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        start = re.search(r"`scripts/review_timing\.py (start [^`]+)`", text)
        transition = re.search(r"`(transition [^`]+)`", text)
        assert start and transition
        with example("quick") as package:
            for command in (start[1], transition[1]):
                arguments = [package if word == "review/supporting" else word for word in command.split()]
                code, output = run_script("review_timing.py", *arguments)
                self.assertEqual(0, code, output)

    def test_a_quick_review_may_read_what_its_gate_points_to(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        bullet = next(row for row in text.splitlines() if row.startswith("  - Read only:"))
        linked = {
            Path(target).name
            for path in (SKILL / "references" / "gates").glob("*.md")
            for target in re.findall(r"\]\(([^)#]+\.md)", path.read_text(encoding="utf-8"))
        }
        self.assertIn("inference-audit.md", linked)
        self.assertIn("any reference that gate points to", bullet)

    def test_the_rules_that_join_the_files_are_read_in_both_modes(self) -> None:
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        quick = next(row for row in text.splitlines() if row.startswith("  - Write the ten files"))
        self.assertIn("with the rules and allowed values that follow it", quick)
        stage = next(row for row in text.splitlines() if row.startswith("| 5. "))
        self.assertIn("(references/output-contracts.md#rules-that-join-the-files)", stage)
        headings = re.findall(r"^## (.+)$", CONTRACTS.read_text(encoding="utf-8"), re.MULTILINE)
        first = headings.index("Files to write by hand")
        self.assertEqual(["Rules that join the files", "Allowed values"], headings[first + 1:first + 3])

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

    def test_the_table_of_allowed_values_matches_the_schemas(self) -> None:
        run = ("run", "properties")
        boundary = (*run, "assessment_boundary", "properties")
        finding = ("findings", "$defs", "finding", "properties")
        external = ("external-sources", "$defs")
        screening = (*external, "candidateScreening", "properties")
        fields = {
            "target.tier": (*run, "target", "properties", "tier"),
            "assessment_boundary.sources[].status": (*boundary, "sources", "items", "properties", "status"),
            "assessment_boundary.appendix": (*boundary, "appendix"),
            "review_posture": ("synthesis", "properties", "review_posture"),
            "critique_basis": (*finding, "critique_basis"),
            "repairability": (*finding, "repairability"),
            "confidence.level": (*finding, "confidence", "properties", "level"),
            "counterargument.result": (*finding, "counterargument", "properties", "result"),
            "fix.strategy": (*finding, "fix", "properties", "strategy"),
            "claim_type": (*external, "claimAssessment", "properties", "claim_type"),
            "claim_assessments[].assessment": (*external, "claimAssessment", "properties", "assessment"),
            "relation_type": (*external, "literatureComparison", "properties", "relation_type"),
            "materiality": (*screening, "materiality"),
            "materiality_effect": (*screening, "materiality_effect"),
            "temporal_relation": (*screening, "temporal_relation"),
            "citation_status": (*screening, "citation_status"),
            "recommended_actions": (*screening, "recommended_actions", "items"),
        }
        written = {}
        for line in section(CONTRACTS.read_text(encoding="utf-8"), "Allowed values").splitlines():
            if line.startswith("| `"):
                field, values = line.strip("| ").split(" | ")
                written[field.strip("`")] = set(backticked(values))
        self.assertEqual({field: enum(*path) for field, path in fields.items()}, written)

    def test_the_boundary_values_match_the_schema(self) -> None:
        for field in ("figures", "equations"):
            line = next(row for row in reference("workflow.md").splitlines() if row.startswith(f"- `{field}`: "))
            self.assertEqual(
                enum("run", "properties", "assessment_boundary", "properties", field),
                set(backticked(line)) - {field},
            )

    def test_every_field_named_with_a_value_exists(self) -> None:
        known = set().union(*(property_names(schema(path.name.split(".")[0])) for path in ASSETS.glob("*.schema.json")))
        for name, text in instructions().items():
            for span in backticked(text):
                pair = re.fullmatch(r"(?:[a-z-]+\.json\.)?([a-z_]+(?:\.[a-z_]+)*): \S.*", span)
                if pair and "/scripts/" not in span:
                    with self.subTest(name, span=span):
                        self.assertEqual(set(), set(pair[1].split(".")) - known)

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


class QualityRuleTests(unittest.TestCase):
    """Each rule answers an error that readers found in finished reports."""

    def test_each_rule_stands_where_the_reviewer_needs_it(self) -> None:
        rules = {
            "comment-style.md": (
                "Never join the low end of one case to the high end of another",
                "Report your own calculation when it changes how a number reads",
                "say what those data still could not settle",
                "name the record that decides",
                "do not put another stock ending in its place",
                "about 40 to 60 words",
                "two to three when the manuscript has only a few hundred words",
                "Name the step that changes the result (solve again, re-estimate, replace the numbers)",
                "Record every assumption of a calculation in `tolerance`",
                "two corrections that push in opposite directions, give the combined result",
                "a narrower claim that the paper or the cited work supports",
                "A minor or editing comment does not print the field",
                "without the comment, so each must be clear alone",
            ),
            "editorial-synthesis.md": (
                "enters the outcome or the treatment is never minor",
                "conflict of scale or units in the headline number belongs here",
                "in opposite directions, say which way the balance goes",
                "Mention every other principal concern there too",
                "When published studies disagree",
                "never part of the point about a claim to be first",
                "name every comment that changes a headline number",
                "removes the statistical support of the headline result belongs here too",
                "explains each problem once, in its comment",
                "Name the paper's own attempts at the main problem",
            ),
            "verification-protocol.md": (
                "It asserts only what the paper or the cited work shows",
                "no cause, number, sign, or scope that another comment disputes",
                "offer no sentence (in `fair_restatement`, which may not be empty, one with a marked slot)",
                "The whole sentence, and not only its new half, is true as it would stand in the paper",
                "read in sequence as the author would paste them, state the finding with its uncertainty",
                "keep the part that is unfavorable to the paper",
                "or a result that it does not show",
                "names what is held fixed and depends on that comment",
                "computed on that sample depend on it",
                "carries the assumptions recorded for it in `computations.json`, also in the opening",
                "Assume that the author has made the earlier repairs",
                "raise its severity and decision role",
                "check each place and name only those that do",
                "supposes a case that the paper rules out",
                "names the studies that disagree and keeps the qualification that the comparison row carries",
            ),
            "literature-frontier.md": (
                "open every hit whose title or abstract points to no effect or the opposite one",
                "Keep the conditions that a source attaches to its result",
                "the reason you record quotes the source's sentence beside the paper's sentence",
                "Describe at most the three or four closest studies",
                "does not describe again a study that this section describes",
                "say in `assessment_note` what must be shown first",
            ),
            "output-contracts.md": (
                "a new solution, estimate, or sample depends on the item that changes it",
            ),
            "design-audit.md": (
                "which agents' problems and equilibrium conditions are displayed, in the text or an appendix, and which only asserted?",
                "The gap is major when the paper claims that all conditions hold.",
            ),
        }
        for name, phrases in rules.items():
            text = reference(name)
            for phrase in phrases:
                with self.subTest(name, phrase=phrase):
                    self.assertIn(phrase, text)
        # The old wording led to a recommendation argued from what another one would need.
        self.assertNotIn("is not the next one down", reference("editorial-synthesis.md"))

    def test_the_priority_levels_in_the_contract_are_the_ones_used(self) -> None:
        levels = {
            level: set(re.findall(r"`([a-z_]+)`", line)) & enum(
                "findings", "$defs", "finding", "properties", "decision_role"
            )
            for line in section(CONTRACTS.read_text(encoding="utf-8"), "`fix-plan.md`").splitlines()
            for level in re.findall(r"^- \*\*(P[012]) ", line)
        }
        self.assertEqual({"P1": {"posture_material", "revision_value"}, "P2": {"polish"}}, {
            level: roles for level, roles in levels.items() if roles
        })
        for level, roles in levels.items():
            for role in roles:
                self.assertEqual(level, bucket({"decision_role": role, "severity": "minor"}))

    def test_no_reference_asks_for_length_without_limit(self) -> None:
        for name, text in instructions().items():
            with self.subTest(name):
                self.assertNotIn("per-comment prose limit", text)
                self.assertNotIn("to meet a length norm", text)

    def test_the_preflight_is_not_said_to_find_every_problem(self) -> None:
        for name, text in instructions().items():
            with self.subTest(name):
                self.assertNotRegex(text, r"lists every (?:remaining )?problem")
        self.assertIn("PDF layout is checked last", (SKILL / "SKILL.md").read_text(encoding="utf-8"))
        gate = section(CONTRACTS.read_text(encoding="utf-8"), "Ship gate")
        self.assertIn("The PDF layout is checked last", gate)
        self.assertIn("is for a finished package", gate)
        with example("quick") as package:
            self.assertEqual(0, preflight(package)[0])
            code, output = run_script("validate_review.py", "--strict-complete", package)
            self.assertNotEqual(0, code)
            self.assertIn("missing audit artifact: evidence/sources.md", output)


class OtherLanguageTests(unittest.TestCase):
    """The rules for papers in Chinese, Japanese, and Korean."""

    def setUp(self) -> None:
        self.guide = reference("other-languages.md")

    def test_the_guide_is_named_where_the_reviewer_needs_it(self) -> None:
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        boundary = next(row for row in skill.splitlines() if row.startswith("| 0. "))
        self.assertIn("Non-English paper: [other-languages.md](references/other-languages.md)", boundary)
        headings = re.findall(r"^## (.+)$", self.guide, re.MULTILINE)
        anchors = {re.sub(r"[^\w -]", "", heading).lower().replace(" ", "-") for heading in headings}
        for name in ("literature-frontier.md", "writing-reference-venue-audit.md"):
            with self.subTest(name):
                self.assertIn(re.search(r"\(other-languages\.md#([^)]+)\)", reference(name))[1], anchors)
        self.assertIn("Give the terms in the paper's language", reference("verification-protocol.md"))
        self.assertIn("A translation of the title or phrase counts as the original", reference("red-lines.md"))
        self.assertIn("quote it in its own language", reference("comment-style.md"))

    def test_the_report_is_in_english_and_quotes_the_paper_in_its_language(self) -> None:
        self.assertIn(
            "Write the report in English. Quote the paper in its own language. In the Issue or Concern say in "
            "English what each quotation states. Give replacement wording, search terms and section names in the "
            "paper's language. Talk with the user in the user's language.",
            self.guide,
        )

    def test_the_guide_and_both_readmes_name_the_same_languages(self) -> None:
        self.assertIn("Papers in Arabic or Hebrew are not supported", self.guide)
        english, chinese = (
            " ".join((ROOT / name).read_text(encoding="utf-8").split()) for name in ("README.md", "README.zh-CN.md")
        )
        self.assertIn("Papers in Chinese, Japanese, or Korean work too", english)
        self.assertIn("Papers in Arabic or Hebrew are not supported", english)
        self.assertIn("中文、日文和韩文论文同样可以评审", chinese)
        self.assertIn("不支持阿拉伯文和希伯来文论文", chinese)

    def test_the_method_table_names_gates_that_exist(self) -> None:
        named = set(re.findall(r"^\|[^|]*\(`([a-z-]+)`\) \|", self.guide, re.MULTILINE))
        self.assertEqual({path.stem for path in (SKILL / "references" / "gates").glob("*.md")}, named)

    def test_a_search_finds_every_name_in_the_method_table(self) -> None:
        self.assertIn("A Korean name of four or more syllables is found with or without its space", self.guide)
        rows = [row.split("|")[2:5] for row in self.guide.splitlines() if row.count("|") == 5][2:]
        names = [name.strip() for row in rows for cell in row for name in cell.split(",")]
        self.assertGreater(len(names), 80)
        for name in names:
            printed = {name}
            if re.search(f"[{HANGUL}]", name):
                printed.add(name.replace(" ", ""))
            for text in printed:
                with self.subTest(name=name, text=text):
                    self.assertTrue(absence_term_pattern(name).search(one_width(text)))

    def test_the_unit_that_the_guide_asks_for_keeps_a_correct_sum(self) -> None:
        self.assertIn('in the largest unit among them: 3400万 beside 1.2亿 is `"0.3400"`', self.guide)
        for values, reported, status in ((["1.2", "0.3400"], "1.5", "match"), (["12000", "3400"], "15000", "mismatch")):
            with self.subTest(values):
                check = {"id": "a", "source_locator": "p. 1", "type": "sum", "values": values, "reported": reported}
                self.assertEqual(status, recompute(check)["status"])

    def test_the_fields_that_keep_the_language_of_the_paper_exist(self) -> None:
        known = set().union(*(property_names(schema(path.name.split(".")[0])) for path in ASSETS.glob("*.schema.json")))
        for start in ("- Copy these from the paper", "- Write these in the paper's language"):
            line = next(row for row in self.guide.splitlines() if row.startswith(start))
            for span in backticked(line):
                with self.subTest(span):
                    self.assertEqual(set(), set(span.split(".")) - known)

    def test_the_scripts_understand_the_place_names_of_the_guide(self) -> None:
        line = next(row for row in self.guide.splitlines() if row.startswith("- Name places as the paper does"))
        places = backticked(line.split(". ", 1)[0])
        self.assertGreater(len(places), 5)
        for place in places:
            with self.subTest(place):
                self.assertRegex(place_in_english(place), r"^(?:section|(?:appendix )?table|figure) [A-Z]?\d+$")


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

    def test_the_examples_are_in_the_state_before_finalizing(self) -> None:
        for mode in ("quick", "full"):
            with self.subTest(mode):
                run = json.loads((EXAMPLES / mode / "run.json").read_text(encoding="utf-8"))
                self.assertEqual("draft", run["status"])
                self.assertEqual("pending", run["stage_status"]["delivery"])
                self.assertIs(False, run["verification_passed"])
        self.assertEqual(0, run["comment_policy"]["minimum_target"])

    def test_the_examples_explain_the_verdict_and_not_the_missing_venue(self) -> None:
        self.assertIn("do not spend it on the missing venue", reference("editorial-synthesis.md"))
        for mode in ("quick", "full"):
            with self.subTest(mode):
                synthesis = json.loads((EXAMPLES / mode / "synthesis.json").read_text(encoding="utf-8"))
                self.assertNotIn("journal", synthesis["posture_rationale"])
                # The report prints the verdict just above it, so the reason uses other words.
                findings = json.loads((EXAMPLES / mode / "findings.json").read_text(encoding="utf-8"))
                verdict, reason = (
                    set(re.findall(r"[a-z]{4,}", text.lower()))
                    for text in (" ".join(technical_verdict(findings, synthesis)), synthesis["posture_rationale"])
                )
                self.assertIn("concern", verdict)
                self.assertEqual(set(), verdict & reason)

    def test_a_marked_slot_and_a_failed_test_can_be_recorded_as_written(self) -> None:
        slot = re.search(r"such as `(\[estimate, [^`]+\])`", reference("comment-style.md"))
        assert slot
        with example("full") as package:
            with edited(package, "findings.json") as value:
                finding = value["findings"][0]
                self.assertEqual("major", finding["severity"])
                finding["fix"]["patch"]["after"] = f"The effect is {slot[1]}."
                finding.update(decision_role="potentially_dispositive", essential=True)
            with edited(package, "run.json") as value:
                value["counts"]["essential"] = 1
            with edited(package, "synthesis.json") as value:
                value["principal_concerns"][0]["decision_effect"] = "potentially_dispositive"
            with edited(package, "evidence/external-sources.json") as value:
                claim = value["frontier_audit"]["claim_assessments"][0]
                claim["fair_restatement"] = "The rule changes debt by [difference after ten years]."
            code, output = preflight(package)
            self.assertEqual(0, code, output)
            for script in ("generate_reports.py", "generate_fix_plan.py"):
                self.assertEqual(0, run_script(script, package)[0])
            self.assertIn("[difference after ten years]", (package / "report.md").read_text(encoding="utf-8"))
            plan = (package / "fix-plan.md").read_text(encoding="utf-8")
            self.assertIn(slot[1], plan.split("## P0", 1)[1].split("## P2", 1)[0])

    def test_the_full_example_shows_the_wording_the_instructions_ask_for(self) -> None:
        findings = json.loads((EXAMPLES / "full/findings.json").read_text(encoding="utf-8"))["findings"]
        scopes = [row["scope_checked"] for row in findings[0]["evidence"] if row["type"] == "absence_scope"]
        self.assertEqual(["Sections 1 to 3."], scopes)
        external = json.loads((EXAMPLES / "full/evidence/external-sources.json").read_text(encoding="utf-8"))
        year = external["sources"][0]["bibliographic_metadata"]["publication_date"][:4]
        audit = external["frontier_audit"]
        # The style guide rules out a last sentence that only reassures the author.
        self.assertNotRegex(findings[1]["reader_effect"], r"\bclear\b")
        self.assertIn(f"({year})", audit["candidate_screening"][0]["recommended_change"])
        claims = json.loads((EXAMPLES / "full/evidence/claims.json").read_text(encoding="utf-8"))
        self.assertEqual(
            claims["claim_families"][0]["occurrences"][0]["text"], audit["claim_assessments"][0]["claim_text"]
        )

    def test_the_full_example_shows_how_units_and_sweep_counts_work(self) -> None:
        coverage = json.loads((EXAMPLES / "full/evidence/coverage.json").read_text(encoding="utf-8"))
        candidates = json.loads((EXAMPLES / "full/evidence/candidates.json").read_text(encoding="utf-8"))
        self.assertGreater(len(coverage["units"]), 1)
        for unit in coverage["units"]:
            self.assertIn("ANC-03", unit["anchor_ids"])
        sweeps = {row["pass_id"] for row in coverage["second_sweep"]["rounds"]}
        refuted = [row["pass_id"] for row in candidates["candidates"] if row["disposition"] == "refuted"]
        self.assertTrue(refuted and not sweeps & set(refuted))
        self.assertEqual(0, coverage["second_sweep"]["rejected_candidate_count"])
        self.assertIn(
            "count only the candidates that the saturation passes raised", reference("exhaustive-audit.md")
        )
        with example("full") as package:
            with edited(package, "evidence/coverage.json") as value:
                value["second_sweep"]["rejected_candidate_count"] = len(refuted)
            self.assertIn("rejected_candidate_count differs", preflight(package)[1])

    def test_a_quick_review_needs_a_passed_verification_stage(self) -> None:
        states = section(reference("workflow.md"), "Stage state")
        self.assertIn("- quick mode: `verification` must read `passed`. Any other stage may read `bounded`", states)
        others = ("intake", "reconstruction", "audit", "counterargument", "synthesis")
        for stages, passes in ((others, True), (("verification",), False)):
            with self.subTest(stages=stages), example("quick") as package:
                with edited(package, "run.json") as run:
                    run["stage_status"].update(dict.fromkeys(stages, "bounded"))
                code, output = preflight(package)
                self.assertEqual(passes, code == 0, output)

    def test_the_rules_that_join_the_files_are_the_ones_enforced(self) -> None:
        rules = section(CONTRACTS.read_text(encoding="utf-8"), "Rules that join the files")

        def wrong_source(package: Path) -> None:
            with edited(package, "findings.json") as value:
                value["findings"][0]["evidence"][0]["source"] = "sources/extracted.md"

        def observation_as_support(package: Path) -> None:
            with edited(package, "evidence/claims.json") as value:
                row = value["reader_map"][0]
                row["evidence_refs"] = [{**ref, "id": "EVD-LOGIC-01-E"} for ref in row["evidence_refs"]]

        def scope_anchor_outside_the_unit(package: Path) -> None:
            with edited(package, "evidence/coverage.json") as value:
                value["units"][0]["anchor_ids"].remove("ANC-03")

        def dimension_without_its_finding(package: Path) -> None:
            with edited(package, "evidence/analytical-audit.json") as value:
                for domain in value["domains"]:
                    for entry in domain["entries"]:
                        entry["finding_ids"] = []

        def consistent_group_without_the_scope_anchor(package: Path) -> None:
            with edited(package, "evidence/writing.json") as value:
                row = next(row for row in value["consistency_groups"] if row["status"] == "consistent")
                row["evidence_refs"] = [ref for ref in row["evidence_refs"] if ref["purpose"] == "direct_support"]

        cases = (
            ("never the extracted Markdown", wrong_source, "source does not match anchor"),
            ("A `reviewer_observation` does not count as support there", observation_as_support,
             "cannot use self-authored representation"),
            ("list the `scope` anchor in each unit that needs it", scope_anchor_outside_the_unit,
             "not assigned to the row's coverage units"),
            ("names the same findings as all of those rows together", dimension_without_its_finding,
             "finding links do not match coverage dimension"),
            ("a `consistent` group cite the `scope` anchor", consistent_group_without_the_scope_anchor,
             "requires a scope-anchored checked_absence reference"),
        )
        for rule, change, message in cases:
            with self.subTest(rule), example("full") as package:
                self.assertIn(rule, rules)
                change(package)
                code, output = preflight(package)
                self.assertNotEqual(0, code)
                self.assertIn(message, output)

    def test_a_contrary_study_read_only_as_an_abstract_can_be_recorded(self) -> None:
        text = reference("literature-frontier.md")
        rule = next(row for row in text.splitlines() if row.startswith("A candidate read only as an abstract"))
        self.assertIn("also add a `contradictory_result` comparison, with `confidence` no higher than `medium`", rule)
        self.assertIn("list it in the `comparison_ids` of the screening row", rule)
        boundary = {
            "reason": "source_access_incomplete", "affected_scope": "One earlier study.",
            "impact": "Its method was not checked.", "completion_condition": "Read the full text.",
        }
        for confidence, accepted in (("medium", True), ("high", False)):
            with self.subTest(confidence=confidence), example("full") as package:
                with edited(package, "evidence/external-sources.json") as value:
                    audit = value["frontier_audit"]
                    audit["literature_comparisons"].append({
                        **audit["literature_comparisons"][0], "id": "LIT-CMP-02", "source_id": "EXT-02",
                        "support_record_ids": ["EXT-02-SUP-01"], "relation_type": "contradictory_result",
                        "assessment_state": "supported", "confidence": confidence,
                        "source_contribution": "The study finds the opposite result.",
                    })
                    screening = audit["candidate_screening"][1]
                    screening.update(
                        comparison_ids=["LIT-CMP-02"], materiality="unresolved", disposition="unresolved",
                        citation_status="unknown", recommended_actions=["resolve_access"],
                    )
                    audit["search_closure"]["unresolved_candidate_ids"] = [screening["id"]]
                    for row in (audit, audit["search_closure"]):
                        row.update(status="bounded", boundary=boundary)
                with edited(package, "run.json") as run:
                    run["stage_status"]["frontier"] = "bounded"
                code, output = preflight(package)
                self.assertEqual(accepted, code == 0, output)
                if not accepted:
                    self.assertIn("requires full-text support for a high-confidence", output)

    def test_a_short_literature_search_is_recorded_as_bounded(self) -> None:
        text = reference("literature-frontier.md")
        rule = next(row for row in text.splitlines() if row.startswith("When literature is in scope, a quick review"))
        written = backticked(rule)
        self.assertEqual(
            ["bounded", "frontier_audit", "search_closure", "claim_search_coverage", "boundary"], written[:5]
        )
        state = {"status": "bounded", "boundary": {
            "reason": "outside_assessment_scope",
            "affected_scope": "The place of the result in the literature.",
            "impact": "The review does not say that the list of studies is complete.",
            "completion_condition": "Run a full search.",
        }}
        self.assertEqual({*state["boundary"], state["boundary"]["reason"]}, set(written[5:]))
        with example("full") as package:
            with edited(package, "evidence/external-sources.json") as value:
                audit = value["frontier_audit"]
                for row in (audit, audit["search_closure"], *audit["claim_search_coverage"]):
                    row.update(state)
            with edited(package, "run.json") as run:
                run["stage_status"]["frontier"] = "bounded"
            code, output = preflight(package)
            self.assertEqual(0, code, output)

    def test_search_terms_are_described_as_they_match(self) -> None:
        spec = importlib.util.spec_from_file_location("query_source", SCRIPTS / "query_source.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules["query_source"] = module
        spec.loader.exec_module(module)
        self.assertIn(
            "a term of more than three characters also matches inside a longer word, as `ratio` does in `calibration`",
            reference("verification-protocol.md"),
        )
        self.assertTrue(module.absence_term_pattern("ratio").search("the calibration"))
        self.assertFalse(module.absence_term_pattern("rat").search("the calibration"))

    def test_the_field_table_says_where_each_field_is_printed(self) -> None:
        text = reference("comment-style.md")
        named = "\n".join(row for row in text.splitlines() if row.startswith("| "))
        marks = {
            "Revision plan": ("fix-plan.md", {
                "minimum_repair": "Limit the proposition to unequal payoffs, mark one.",
                "fix.patch": {"before": "every parameter value", "after": "Mark three."},
                "fix.claim_narrowing_alternative": "Mark four is the narrower claim.",
                "fix.resolved_when": "Both sentences cover equal payoffs, mark five.",
                "fix.publishability": "The main result can be trusted, mark six.",
            }),
            "Report": ("report.md", {
                "fix.how": "Rewrite the sentence after it as well, mark two.",
                "rationale": "The proposition fails at one value, mark seven.",
                "upgrade_condition": "Restate the proposition, mark eight.",
                "claim_text": "The action is unique, mark nine.",
                "assessment_note": "Earlier work covers this case, mark ten.",
                "fair_restatement": "The action is unique off the boundary, mark eleven.",
            }),
        }
        with example("full") as package:
            with edited(package, "findings.json") as value:
                finding = value["findings"][0]
                finding["repairability"] = "claim_narrowing"
                finding["fix"]["strategy"] = "narrow_claim"
                for field, mark in {**marks["Revision plan"][1], "fix.how": marks["Report"][1]["fix.how"]}.items():
                    owner = finding["fix"] if field.startswith("fix.") else finding
                    owner[field.removeprefix("fix.")] = mark
                finding["related_locations"][0] = "Mark twelve"
                # The narrower claim is printed only where it is the repair and no patch gives the wording.
                other = value["findings"][1]
                other["repairability"] = "claim_narrowing"
                other["fix"].update(
                    patch=None, claim_narrowing_alternative=finding["fix"]["claim_narrowing_alternative"],
                )
            with edited(package, "synthesis.json") as value:
                value["principal_concerns"][0].update(
                    {key: marks["Report"][1][key] for key in ("rationale", "upgrade_condition")}
                )
            with edited(package, "evidence/external-sources.json") as value:
                value["frontier_audit"]["claim_assessments"][0].update(
                    {key: marks["Report"][1][key] for key in ("claim_text", "assessment_note", "fair_restatement")}
                )
            for script in ("generate_reports.py", "generate_fix_plan.py"):
                code, output = run_script(script, package)
                self.assertEqual(0, code, output)
            for document, fields in marks.values():
                printed = (package / document).read_text(encoding="utf-8")
                for field, mark in fields.items():
                    with self.subTest(field):
                        self.assertIn(f"`{field}`", named)
                        self.assertIn(re.search(r"[Mm]ark \w+", str(mark))[0], printed)
            self.assertNotIn("Mark three", (package / "report.md").read_text(encoding="utf-8"))
            self.assertIn("Mark twelve", (package / "fix-plan.md").read_text(encoding="utf-8"))

    def test_a_comment_need_not_end_on_a_concession(self) -> None:
        # The field is required and printed, so a stock limit used to close every comment.
        self.assertIn(
            "repeat there the sentence of `why_it_matters` that says what the evidence shows",
            reference("comment-style.md"),
        )
        with example("quick") as package:
            with edited(package, "findings.json") as value:
                finding = value["findings"][0]
                shown = "The proposition therefore contradicts the paper's own calculation"
                self.assertIn(shown, finding["why_it_matters"])
                sentences = re.split(r"(?<=\.) ", finding["why_it_matters"])
                finding["evidence_boundary"] = next(row for row in sentences if row.startswith(shown))
                last = re.split(r"(?<=\.) ", finding["reader_effect"])[-1]
            code, output = preflight(package)
            self.assertEqual(0, code, output)
            self.assertEqual(0, run_script("generate_reports.py", package)[0])
            report = (package / "report.md").read_text(encoding="utf-8")
            self.assertEqual(1, report.count(shown))
            self.assertIn(f"{last}\n\n**Suggestions**:", report)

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
