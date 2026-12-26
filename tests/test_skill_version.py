#!/usr/bin/env python3
"""A finalized package keeps the wording of the skill version that wrote it."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "econ-review" / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
sys.path.insert(0, str(SCRIPTS))
import skill_version  # noqa: E402

SPEC = importlib.util.spec_from_file_location("version_finalizer", SCRIPTS / "finalize_review.py")
assert SPEC and SPEC.loader
FINALIZER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FINALIZER)

# One reader-visible sentence or heading from each generated file that the
# validator compares with the text it would write today.
REWORDED = {
    "editing-comments.md": ("# Editing comments", "# Editing remarks"),
    "evidence/sources.md": ("# ", "# Earlier "),
    "evidence/verification.md": ("This audit is generated", "This audit was generated"),
    "evidence/coverage.md": ("# ", "# Earlier "),
    "fix-plan.md": ("Work through P0, then P2", "Start with P0 and end with P2"),
}


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resign(target: Path) -> None:
    receipt = read(target / "finalization.json")
    receipt["artifacts"] = {
        relative: hashlib.sha256((target / relative).read_bytes()).hexdigest()
        for relative in receipt["artifacts"]
    }
    write(target / "finalization.json", receipt)


class SkillVersionTests(unittest.TestCase):
    def package(self, version: str | None, *, reword: bool = True) -> Path:
        temporary = Path(tempfile.mkdtemp(prefix="econ-review-version-"))
        self.addCleanup(shutil.rmtree, temporary, ignore_errors=True)
        target = temporary / "review"
        shutil.copytree(FIXTURE, target)
        run = read(target / "run.json")
        versions = run["provenance"].setdefault("package_versions", {})
        versions.pop(skill_version.PACKAGE_NAME, None)
        if version is not None:
            versions[skill_version.PACKAGE_NAME] = version
        write(target / "run.json", run)
        if reword:
            for relative, (before, after) in REWORDED.items():
                text = (target / relative).read_text(encoding="utf-8")
                self.assertIn(before, text, relative)
                (target / relative).write_text(text.replace(before, after, 1), encoding="utf-8")
        resign(target)
        return target

    def test_fixture_was_written_by_this_version(self) -> None:
        # Otherwise its --check would skip the comparison with today's generators.
        self.assertEqual(
            skill_version.recorded_skill_version(read(FIXTURE / "run.json")),
            skill_version.SKILL_VERSION,
        )

    def test_package_from_another_version_keeps_its_wording(self) -> None:
        for version in (None, "0.0.1"):
            with self.subTest(version=version):
                target = self.package(version)
                with mock.patch.object(FINALIZER, "run_generators") as generators:
                    self.assertEqual(FINALIZER.check(target), [])
                generators.assert_not_called()

    def test_repeated_recommendation_is_judged_only_in_todays_wording(self) -> None:
        # Version 0.3.3 accepted a short sentence that stands twice in one field.
        for version, expected in ((None, False), (skill_version.SKILL_VERSION, True)):
            with self.subTest(version=version):
                target = self.package(version, reword=False)
                path = target / "report.md"
                text = path.read_text(encoding="utf-8")
                self.assertIn("**Suggestions**: ", text)
                path.write_text(text.replace(
                    "**Suggestions**: ", "**Suggestions**: State the tie rule. State the tie rule. ", 1,
                ), encoding="utf-8")
                resign(target)
                errors = FINALIZER.validate_review(target)
                self.assertIs(
                    any("repeats recommendation content" in error for error in errors), expected, errors,
                )

    def test_package_from_another_version_must_still_match_its_receipt(self) -> None:
        for relative in ("report.md", "run.json", "findings.json", "paper-review.pdf"):
            with self.subTest(relative=relative):
                target = self.package(None)
                with (target / relative).open("ab") as handle:
                    handle.write(b"\n")
                self.assertIn(
                    f"finalized artifact changed after finalization: {relative}",
                    FINALIZER.check(target),
                )

    def test_package_from_this_version_is_compared_with_todays_wording(self) -> None:
        target = self.package(skill_version.SKILL_VERSION)
        errors = "\n".join(FINALIZER.validate_review(target))
        for relative in REWORDED:
            if relative != "fix-plan.md":  # compared by the generator replay in check()
                self.assertIn(f"{relative} is not synchronized", errors)
        with mock.patch.object(FINALIZER, "run_generators") as generators:
            FINALIZER.check(target)
        generators.assert_called_once()

    def test_reopened_package_is_compared_with_todays_wording(self) -> None:
        target = self.package(None)
        run = read(target / "run.json")
        run["status"] = "draft"
        self.assertFalse(skill_version.keeps_earlier_wording(target, run))

    def test_finalizer_records_the_version_beside_other_packages(self) -> None:
        target = self.package(None, reword=False)
        run = read(target / "run.json")
        run["provenance"]["package_versions"] = {"pypdf": "6.0.0"}
        write(target / "run.json", run)
        with (
            mock.patch.object(skill_version, "SKILL_VERSION", "9.9.9"),
            mock.patch.object(FINALIZER, "run_generators"),
        ):
            FINALIZER.finalize(target)
            self.assertEqual(FINALIZER.check(target), [])
        self.assertEqual(
            read(target / "run.json")["provenance"]["package_versions"],
            {"pypdf": "6.0.0", "econ-review": "9.9.9"},
        )


if __name__ == "__main__":
    unittest.main()
