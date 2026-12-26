#!/usr/bin/env python3
"""The Review Desk demo package must stay a faithful delivery of the fixture."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "econ-review" / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
DEMO = ROOT / "docs" / "sample-review" / "review"


def load_delivery_module():
    sys.path.insert(0, str(SCRIPTS))
    try:
        spec = importlib.util.spec_from_file_location("create_delivery_demo_test", SCRIPTS / "create_delivery.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SCRIPTS))


def tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class DemoReviewPackageTests(unittest.TestCase):
    def test_supporting_folder_is_the_canonical_fixture(self) -> None:
        self.assertEqual(tree(DEMO / "supporting"), tree(FIXTURE))
        self.assertEqual((DEMO / "paper-review.pdf").read_bytes(), (FIXTURE / "paper-review.pdf").read_bytes())

    def test_reader_files_match_the_delivery_generator(self) -> None:
        module = load_delivery_module()
        self.assertEqual((DEMO / "README.md").read_text(encoding="utf-8"), module.delivery_readme(FIXTURE))
        include_writing = (FIXTURE / "editing-comments.md").is_file()
        for source, destination in module.READER_FILES.items():
            if not (FIXTURE / source).is_file():
                continue
            expected = (FIXTURE / source).read_text(encoding="utf-8")
            if source in {"report.md", "editing-comments.md", "fix-plan.md"}:
                expected = module.reader_markdown(expected, include_writing=include_writing, include_round=False)
            self.assertEqual((DEMO / destination).read_text(encoding="utf-8"), expected, destination)
        expected_files = {"README.md", "paper-review.pdf"} | {
            destination for source, destination in module.READER_FILES.items() if (FIXTURE / source).is_file()
        }
        top_level = {path.relative_to(DEMO).as_posix() for path in DEMO.rglob("*") if path.is_file()} - {
            f"supporting/{name}" for name in tree(FIXTURE)
        }
        self.assertEqual(top_level, expected_files)

    def test_delivery_readme_lists_contents_as_prose_and_explains_review_desk(self) -> None:
        module = load_delivery_module()
        self.assertEqual(module.combined_contents("the referee report", "the revision plan"), "the referee report and the revision plan")
        self.assertEqual(
            module.combined_contents("the referee report", "the editing comments", "the revision plan"),
            "the referee report, the editing comments, and the revision plan",
        )
        readme = module.delivery_readme(FIXTURE)
        self.assertIn("## Open the review in Review Desk", readme)
        self.assertIn("http://127.0.0.1:48127/", readme)
        self.assertIn("## Next round", readme)
        self.assertIn("review-actions.json", readme)
        # Name the viewer's real control and an idempotent way to reprint the launch command.
        self.assertIn("**Download decisions**", readme)
        self.assertIn("--support-only --global --with-review-desk --dry-run", readme)
        self.assertIn("the printed command will not work yet", readme)

    def test_delivery_readme_does_not_count_editing_comments_without_an_editing_pass(self) -> None:
        module = load_delivery_module()
        self.assertIn("1 substantive comment; 1 editing comment.**", module.delivery_readme(FIXTURE))
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "review"
            shutil.copytree(FIXTURE, target)
            ledger = json.loads((target / "findings.json").read_text(encoding="utf-8"))
            ledger["findings"] = [row for row in ledger["findings"] if row.get("report_channel") != "writing"]
            (target / "findings.json").write_text(json.dumps(ledger), encoding="utf-8")
            # An editing pass that found nothing may say so.
            self.assertIn("1 substantive comment; 0 editing comments.**", module.delivery_readme(target))
            (target / "editing-comments.md").unlink()
            readme = module.delivery_readme(target)
            self.assertIn("1 substantive comment. This review did not check the writing.**", readme)
            self.assertNotIn("0 editing comments", readme)

    def test_delivery_readme_describes_the_review_that_was_done(self) -> None:
        module = load_delivery_module()
        cases = (
            # mode, posture, venue, expected, unexpected
            ("full", "not_assessed", None,
             "Recommendation: Not assessed, because no target journal was named.", "A quick review"),
            ("quick", "not_assessed", "Journal of Examples", "Recommendation: Not assessed. ", "because no target"),
            ("quick", "weak_r_and_r", "Journal of Examples",
             "A quick review looks for the main problems and does not list every one.", "The main claim"),
        )
        for mode, posture, venue, expected, unexpected in cases:
            with self.subTest(mode=mode, posture=posture), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "review"
                shutil.copytree(FIXTURE, target)
                run = json.loads((target / "run.json").read_text(encoding="utf-8"))
                run["mode"] = mode
                run["target"]["venue"] = venue
                (target / "run.json").write_text(json.dumps(run), encoding="utf-8")
                synthesis = json.loads((target / "synthesis.json").read_text(encoding="utf-8"))
                synthesis["review_posture"] = posture
                (target / "synthesis.json").write_text(json.dumps(synthesis), encoding="utf-8")
                readme = module.delivery_readme(target)
                self.assertIn(expected, readme)
                self.assertNotIn(unexpected, readme)
                self.assertNotIn("exhaustive", readme)
                if posture == "not_assessed":
                    lead = readme.split("\n\n", 2)[1]
                    self.assertTrue(lead.startswith("**The main claim is not yet supported."), lead)


if __name__ == "__main__":
    unittest.main()
