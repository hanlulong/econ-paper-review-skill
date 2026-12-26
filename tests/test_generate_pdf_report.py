#!/usr/bin/env python3
"""Regression tests for the professional PDF and clean delivery projection."""

from __future__ import annotations

import contextlib
import importlib.util
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "generate_pdf_report.py"
FINALIZER = ROOT / "econ-review" / "scripts" / "finalize_review.py"
DELIVERY = ROOT / "econ-review" / "scripts" / "create_delivery.py"
FIXTURE = ROOT / "tests" / "fixtures" / "valid-review"
SPEC = importlib.util.spec_from_file_location("generate_pdf_report", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)
DELIVERY_SPEC = importlib.util.spec_from_file_location("create_delivery_test", DELIVERY)
assert DELIVERY_SPEC and DELIVERY_SPEC.loader
DELIVERY_MODULE = importlib.util.module_from_spec(DELIVERY_SPEC)
sys.modules[DELIVERY_SPEC.name] = DELIVERY_MODULE
DELIVERY_SPEC.loader.exec_module(DELIVERY_MODULE)


class GeneratePdfReportTests(unittest.TestCase):
    def copy_fixture(self, temporary: str, name: str = "review") -> Path:
        target = Path(temporary) / name
        shutil.copytree(FIXTURE, target)
        return target

    def test_checked_in_sample_pdf_contains_no_internal_provenance(self) -> None:
        sample = ROOT / "docs" / "sample-review" / "paper-review.pdf"
        reader = PdfReader(sample)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        forbidden = re.compile(
            r"(?:"
            r"\b(?:SRC-[0-9]{2,}(?:-PDF-B[0-9]{4,})?|ANC-[0-9]{2,}|PDF-B[0-9]{4,})\b"
            r"|\bbbox\s*(?:[:=]\s*|\s+)[-+]?(?:[0-9]|\.[0-9])"
            r"|\b(?:block_id|anchor_id|source_id)\s*[:=]\s*\S+"
            r"|\bpage\s*=\s*[0-9]+"
            r")",
            re.IGNORECASE,
        )
        self.assertIsNone(forbidden.search(text))
        self.assertNotIn("Package verification", text)
        self.assertNotIn("Assessment Boundary", text)

    def test_the_notes_of_the_tex_renderer_are_printed(self) -> None:
        profile = mock.Mock(diagnostics=("report.md, EMP-01: the PDF cannot show ㊙",))
        with tempfile.TemporaryDirectory() as temporary:
            (Path(temporary) / "review").mkdir()
            command = ["generate_pdf_report.py", f"{temporary}/review", "--output", f"{temporary}/out.pdf"]
            with mock.patch.object(MODULE.sys, "argv", command), \
                    mock.patch.object(MODULE, "build_professional_pdf", return_value=(b"%PDF-1.4\n", profile)), \
                    mock.patch("builtins.print") as printed:
                self.assertEqual(MODULE.main(), 0)
        self.assertEqual(printed.call_args_list[0], mock.call("note: report.md, EMP-01: the PDF cannot show ㊙"))

    def test_auto_renderer_uses_reportlab_when_tex_health_checks_fail(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            output = Path(temporary) / "paper-review.pdf"
            sentinel = b"%PDF-1.4\nhealth-fallback"
            with mock.patch.object(
                MODULE,
                "select_healthy_renderer",
                return_value=(None, ("latexmk-lualatex: minimal compile failed (1)",)),
            ), mock.patch.object(MODULE, "build_pdf", return_value=sentinel) as reportlab_build, \
                    mock.patch.object(MODULE, "render_review_pdf") as latex_build:
                data, profile = MODULE.build_professional_pdf(
                    target,
                    output,
                    page_size="letter",
                    font_dir=None,
                    renderer="auto",
                )
            self.assertEqual(data, sentinel)
            self.assertIsNone(profile)
            reportlab_build.assert_called_once()
            latex_build.assert_not_called()

    def test_auto_renderer_passes_health_selected_backend_to_full_render(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            output = Path(temporary) / "paper-review.pdf"
            rendered = mock.Mock(pdf_bytes=b"%PDF-1.4\nselected", profile=mock.Mock())
            with mock.patch.object(
                MODULE,
                "select_healthy_renderer",
                return_value=("lualatex", ("lualatex: healthy",)),
            ), mock.patch.object(MODULE, "render_review_pdf", return_value=rendered) as latex_build:
                data, profile = MODULE.build_professional_pdf(
                    target,
                    output,
                    page_size="letter",
                    font_dir=None,
                    renderer="auto",
                )
            self.assertEqual(data, rendered.pdf_bytes)
            self.assertIs(profile, rendered.profile)
            self.assertEqual(latex_build.call_args.kwargs["renderer"], "lualatex")

    def test_a_font_missing_from_tex_leaves_the_report_to_reportlab(self) -> None:
        problem = MODULE.LatexInstallError("lualatex: no Japanese font;\n- install one")
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(MODULE, "select_healthy_renderer", return_value=("lualatex", ())), \
                mock.patch.object(MODULE, "_latex_is_available", return_value=True), \
                mock.patch.object(MODULE, "render_review_pdf", side_effect=problem):
            target = self.copy_fixture(temporary)

            def build(renderer: str):
                return MODULE.build_professional_pdf(
                    target, Path(temporary) / "out.pdf", page_size="letter", font_dir=None, renderer=renderer,
                )

            with contextlib.redirect_stdout(io.StringIO()) as printed:
                data, profile = build("auto")
            with self.assertRaises(MODULE.LatexInstallError):
                build("lualatex")
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertIsNone(profile)
        self.assertRegex(printed.getvalue(), r"^note: this PDF is made without LaTeX\. lualatex: no Japanese font; - install one\n$")

    def test_pdf_is_deterministic_and_contains_every_reader_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            first = Path(temporary) / "first.pdf"
            second = Path(temporary) / "second.pdf"
            first_bytes = MODULE.build_pdf(target, first, page_size="letter", font_dir=None)
            second_bytes = MODULE.build_pdf(target, second, page_size="letter", font_dir=None)
            self.assertEqual(first_bytes, second_bytes)
            first.write_bytes(first_bytes)
            reader = PdfReader(first)
            self.assertGreater(len(reader.pages), 3)
            self.assertNotEqual(reader.metadata.author, "econ-review")
            self.assertNotEqual(reader.metadata.creator, "econ-review")
            self.assertNotEqual(reader.metadata.producer, "econ-review")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            normalized_text = " ".join(text.split())
            for expected in (
                "A Boundary Case in a Static Signaling Model",
                "Referee Report",
                "Referee report",
                "Detailed Comments (1)",
                "Editing comments",
                "Detailed Editing Comments (1)",
                "Revision plan",
            ):
                self.assertIn(expected, normalized_text)
            for excluded in (
                "Paper reconstruction",
                "Package verification",
                "Reader and claim audit",
                "schema_version",
                "SHA-256",
                "finalization receipt",
                "LOGIC-01",
                "WRT-01",
                "Linked findings",
                "verified render",
                "Result: Issue",
                "Checked:",
                "Economic Paper Review",
                "Full review",
                "Author revision",
                "Prepared for author revision",
                "Pending",
            ):
                self.assertNotIn(excluded, text)
            contents = reader.pages[1].extract_text() or ""
            for destination in (
                "Referee report", "Detailed Comments (1)", "Editing comments",
                "Detailed Editing Comments (1)", "Revision plan",
                "Overall assessment", "Recommendation and main grounds",
                "Editing assessment", "Highest-return editing revisions",
                "How to use this plan", "P0 — essential before submission",
            ):
                self.assertIn(destination, contents)

    def test_pdf_paths_reject_visible_audit_locators_but_ignore_hidden_links(self) -> None:
        hidden = "<!-- anchor_id=ANC-99; source_id=SRC-99 -->\nReadable report text."
        MODULE.assert_author_facing_markdown_safe(hidden, "report.md")
        with self.assertRaisesRegex(ValueError, "exposes an internal source"):
            MODULE.assert_author_facing_markdown_safe(
                "Location: PDF p. 4, bbox 1,2,3,4, block SRC-01-PDF-B0247",
                "report.md",
            )
        for leaked in (
            "Location block=ABC123",
            "Location block id=ABC123",
            "Location SHA256: " + "a" * 64,
            "Location parser_method=poppler",
        ):
            with self.subTest(leaked=leaked), self.assertRaisesRegex(
                ValueError, "exposes an internal source"
            ):
                MODULE.assert_author_facing_markdown_safe(leaked, "report.md")
        for ordinary in (
            "The preferred estimator uses Method=OLS results.",
            "The household block: equations (3) to (5) inherits the tie.",
        ):
            MODULE.assert_author_facing_markdown_safe(ordinary, "report.md")

        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            report_path = target / "report.md"
            report_path.write_text(
                report_path.read_text(encoding="utf-8")
                + "\nLocation: anchor_id=ANC-99\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "author-facing document report.md"):
                MODULE._latex_documents(target)
            with self.assertRaisesRegex(ValueError, "author-facing document report.md"):
                MODULE.build_pdf(
                    target,
                    Path(temporary) / "unsafe.pdf",
                    page_size="letter",
                    font_dir=None,
                )

    def test_round_progress_follows_referee_report_in_pdf_order(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            round_path = target / "evidence" / "round-reconciliation.md"
            sentinel = "The reviewer independently rechecked every prior comment."
            round_path.write_text(
                "# What Changed Since the Prior Review\n\n" + sentinel + "\n",
                encoding="utf-8",
            )
            manifest_path = target / "review-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["documents"].append({
                "id": "round-progress",
                "title": "What changed since the prior review",
                "group": "overview",
                "path": "evidence/round-reconciliation.md",
                "order": 20,
            })
            manifest_path.write_text(
                json.dumps(manifest, indent=2) + "\n",
                encoding="utf-8",
            )

            entries = MODULE.document_entries(target)
            paths = [entry.path for entry in entries]
            self.assertLess(paths.index("report.md"), paths.index("evidence/round-reconciliation.md"))
            self.assertLess(paths.index("evidence/round-reconciliation.md"), paths.index("editing-comments.md"))

            output = Path(temporary) / "round-progress.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            text = "\n".join(page.extract_text() or "" for page in PdfReader(output).pages)
            self.assertIn("What changed since the prior review", text)
            self.assertIn(sentinel, text)

    def test_default_pdf_font_source_and_reportlab_version_are_fixed(self) -> None:
        import reportlab

        requirements = (ROOT / "econ-review" / "requirements-core.txt").read_text(encoding="utf-8")
        self.assertIn("reportlab==5.1.0", requirements)
        self.assertEqual(reportlab.__version__, "5.1.0")
        packaged = tuple(MODULE._safe_font_file(path) for path in MODULE._packaged_font_paths())
        self.assertTrue(all(packaged))
        with mock.patch.object(MODULE.platform, "system", return_value="Windows"):
            windows = MODULE.register_fonts(None)
        with mock.patch.object(MODULE.platform, "system", return_value="Darwin"):
            mac = MODULE.register_fonts(None)
        self.assertEqual(windows, mac)
        self.assertEqual(windows.body, "ERBody")

    @unittest.skipUnless(
        shutil.which("latexmk") and shutil.which("lualatex"),
        "fixture records renderer latexmk-lualatex; install TeX Live or MacTeX",
    )
    def test_check_detects_stale_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            output = Path(temporary) / "report.pdf"
            generated = subprocess.run(
                [sys.executable, str(SCRIPT), str(target), "--output", str(output)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(generated.returncode, 0, generated.stderr)
            with (target / "report.md").open("a", encoding="utf-8") as handle:
                handle.write("\nA newly verified comment.\n")
            checked = subprocess.run(
                [sys.executable, str(SCRIPT), str(target), "--output", str(output), "--check"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(checked.returncode, 0)
            self.assertIn("not synchronized", checked.stderr)

    def test_manifest_path_traversal_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            manifest_path = target / "review-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["documents"][0]["path"] = "../outside.md"
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unsafe|canonical relative"):
                MODULE.document_entries(target)

    def test_font_discovery_has_native_mac_windows_and_linux_candidates(self) -> None:
        candidates = [str(path).replace("\\", "/") for row in MODULE._font_candidates() for path in row]
        self.assertTrue(any("/System/Library/Fonts/" in path for path in candidates))
        self.assertTrue(any(path.startswith("C:/Windows/Fonts/") for path in candidates))
        self.assertTrue(any("/usr/share/fonts/" in path for path in candidates))

    def test_windows_font_discovery_honors_nondefault_system_and_user_roots(self) -> None:
        with mock.patch.object(MODULE.platform, "system", return_value="Windows"), \
                mock.patch.dict(MODULE.os.environ, {
                    "WINDIR": "D:/Windows",
                    "LOCALAPPDATA": "D:/Profiles/reviewer/AppData/Local",
                }, clear=True):
            candidates = [
                str(path).replace("\\", "/")
                for row in MODULE._font_candidates()
                for path in row
            ]
        self.assertIn("D:/Windows/Fonts/arial.ttf", candidates)
        self.assertIn(
            "D:/Profiles/reviewer/AppData/Local/Microsoft/Windows/Fonts/DejaVuSans.ttf",
            candidates,
        )

    def test_pdf_builder_does_not_create_the_requested_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            output = Path(temporary) / "absent" / "paper-review.pdf"
            data = MODULE.build_pdf(target, output, page_size="letter", font_dir=None)
            self.assertTrue(data.startswith(b"%PDF-"))
            self.assertFalse(output.parent.exists())

    def test_revision_plan_pdf_distinguishes_unordered_and_ordered_lists_and_hides_relative_links(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            plan = target / "fix-plan.md"
            plan.write_text(
                plan.read_text(encoding="utf-8")
                + "\n\n## Rendering regression\n\n"
                + "- Alpha bullet\n- Beta bullet\n\n"
                + "1. First ordered\n2. Second ordered\n3. Third ordered\n\n"
                + "Read the [revision plan](fix-plan.md).\n",
                encoding="utf-8",
            )
            output = Path(temporary) / "rendering.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            text = "\n".join(page.extract_text() or "" for page in PdfReader(output).pages)
            self.assertIn("Alpha bullet", text)
            self.assertIn("Beta bullet", text)
            self.assertIn("Read the revision plan.", " ".join(text.split()))
            self.assertNotIn("[revision plan](fix-plan.md)", text)
            self.assertRegex(text, r"(?m)^-\s+Alpha bullet$")
            self.assertRegex(text, r"(?m)^-\s+Beta bullet$")
            self.assertRegex(text, r"(?m)^1\s+First ordered$")
            self.assertRegex(text, r"(?m)^2\s+Second ordered$")
            self.assertRegex(text, r"(?m)^3\s+Third ordered$")
            self.assertNotRegex(text, r"(?m)^1\s+(?:Alpha|Beta) bullet$")
            self.assertNotRegex(
                text,
                r"(?m)^1\s+(?:Severity|Action|Payoff|Done when|Effort|Dependencies):",
            )

    def test_detailed_comment_headings_do_not_fill_the_contents_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            report = target / "report.md"
            sentinel = "TOC sentinel detailed comment"
            report.write_text(
                report.read_text(encoding="utf-8") + f"\n\n### 99. Appendix: {sentinel}\n\nBody.\n",
                encoding="utf-8",
            )
            output = Path(temporary) / "toc.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            pages = [page.extract_text() or "" for page in PdfReader(output).pages]
            body_page = next(index for index, text in enumerate(pages) if sentinel in text)
            self.assertGreater(body_page, 1)
            self.assertNotIn(sentinel, "\n".join(pages[1:body_page]))

    def test_legacy_audit_documents_are_excluded_from_pdf_and_contents(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            sentinel = "INTERNAL AUDIT SENTINEL MUST NOT APPEAR"
            audit_path = target / "evidence" / "verification.md"
            audit_path.write_text(audit_path.read_text(encoding="utf-8") + f"\n\n## {sentinel}\n", encoding="utf-8")
            manifest_path = target / "review-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["documents"].append({
                "id": "legacy-audit",
                "title": "Package verification",
                "group": "audit",
                "path": "evidence/verification.md",
                "order": 99,
            })
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            output = Path(temporary) / "author-only.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            text = "\n".join(page.extract_text() or "" for page in PdfReader(output).pages)
            self.assertNotIn("Package verification", text)
            self.assertNotIn(sentinel, text)

    def test_oversized_markdown_table_row_splits_across_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            report = target / "report.md"
            long_cell = " ".join(["explanation"] * 1800)
            report.write_text(
                report.read_text(encoding="utf-8")
                + f"\n\n## Long-cell regression\n\n| Item | Explanation |\n|---|---|\n| One | {long_cell} |\n",
                encoding="utf-8",
            )
            output = Path(temporary) / "long-table.pdf"
            data = MODULE.build_pdf(target, output, page_size="letter", font_dir=None)
            self.assertTrue(data.startswith(b"%PDF-"))

    @unittest.skipIf(os.name == "nt", "symlink creation is privilege-dependent on Windows")
    def test_direct_pdf_generation_rejects_symlinked_package_content(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            run = target / "run.json"
            outside = Path(temporary) / "outside-run.json"
            outside.write_bytes(run.read_bytes())
            run.unlink()
            run.symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "links or junctions"):
                MODULE.build_pdf(target, Path(temporary) / "unsafe.pdf", page_size="letter", font_dir=None)

    def test_pdf_hides_legacy_internal_evidence_labels(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            report_path = target / "report.md"
            report_path.write_text(
                report_path.read_text(encoding="utf-8")
                + "\n\n## Legacy display check\n\n"
                + "**Relevant text**:\n\n"
                + "> [Reviewer observation] A reviewer-derived comparison.\n\n"
                + "> [Rendered transcription] An authenticated source transcription.\n",
                encoding="utf-8",
            )
            output = Path(temporary) / "legacy.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            text = "\n".join(page.extract_text() or "" for page in PdfReader(output).pages)
            self.assertIn("A reviewer-derived comparison.", text)
            self.assertIn("An authenticated source transcription.", text)
            self.assertNotIn("[Reviewer observation]", text)
            self.assertNotIn("[Rendered transcription]", text)

    def test_stars_links_and_quotations_survive_in_the_reportlab_pdf(self) -> None:
        doi = "https://doi.org/10.1016/S0304-3932(02)00116-7"
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            report = target / "report.md"
            report.write_text(
                report.read_text(encoding="utf-8")
                + "\n\n## Rendering check\n\n"
                + "We see 0.031*** (0.010) and 0.012*** (0.004) if p<c, not p>c, at 5% & $20,000-$30,000.\n\n"
                + "Then 0.12** for men but 0.05** for women, with $q^*$ and $p^*$.\n\n"
                + f"**Smets (2003), [A \\[new\\] model](<{doi}>).** See [comparator 1]({doi}).\n\n"
                + "> B_{t+1}=B_t; *** p<0.01, ** p<0.05, * p<0.1\n\n"
                + "Replace “1990-2000” with “1990–2000”.\n\n"
                + "| Object | Form |\n|---|---|\n| Posterior | P(A\\|B) |\n",
                encoding="utf-8",
            )
            output = Path(temporary) / "hard.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            reader = PdfReader(output)
        text = " ".join(" ".join((page.extract_text() or "") for page in reader.pages).split())
        for expected in (
            "0.031*** (0.010) and 0.012*** (0.004) if p<c, not p>c, at 5% & $20,000-$30,000.",
            "0.12** for men but 0.05** for women, with q* and p*.",
            "A [new] model",
            "B_{t+1}=B_t; *** p<0.01, ** p<0.05, * p<0.1",
            "“1990-2000” with “1990–2000”",
            "P(A|B)",
        ):
            self.assertIn(expected, text)
        addresses = {
            annotation.get_object()["/A"]["/URI"]
            for page in reader.pages
            for annotation in page.get("/Annots") or []
            if "/URI" in annotation.get_object().get("/A", {})
        }
        self.assertEqual(addresses, {doi})

    def test_reportlab_keeps_the_quotation_with_the_issue_and_the_concern(self) -> None:
        comments = "".join(
            f"## PART{number:02}\n\n### {number}. Section {number}: A title\n"
            f"<!-- finding_id: EMP-{number:02} -->\n\n"
            f"**Issue**: OPEN{number:02} The point is stated in this sentence.\n\n**Relevant text**:\n\n"
            f"> {'The manuscript says so. ' * 9}\n\n**Concern**: START{number:02} "
            f"{'The reason follows here. ' * (18 + 5 * number)}\n\n**Suggestions**: Repair it.\n\n"
            for number in range(1, 13)
        )
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            (target / "report.md").write_text(
                f"# Referee report\n\n{comments}", encoding="utf-8",
            )
            output = Path(temporary) / "portable.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            pages = [page.extract_text() or "" for page in PdfReader(output).pages]
        for number in range(1, 13):
            with self.subTest(comment=number):
                (page,) = [text for text in pages if f"OPEN{number:02}" in text]
                self.assertIn(f"PART{number:02}", page)
                self.assertIn(f"START{number:02}", page)

    def test_a_missing_letter_stops_the_portable_pdf_and_a_missing_sign_does_not(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            output = Path(temporary) / "out.pdf"
            report = target / "report.md"
            original = report.read_text(encoding="utf-8")
            finding = re.search(r"finding_id: (\S+)", original).group(1)
            command = [
                sys.executable, str(SCRIPT), str(target), "--renderer", "reportlab", "--output", str(output),
            ]
            for text, place, code in (
                ("ก", rf"\n- report\.md, {finding}: the PDF cannot show ก \(U\+0E01\)", 1),
                ("ص", rf"\n- report\.md, {finding}: .*ص \(U\+0635\); Arabic and Hebrew are not supported", 1),
                ("[0, 1](see ก)", rf"\n- report\.md, {finding}: the PDF cannot show ก \(U\+0E01\)", 1),
                ("㊙ [a](https://example.org/ก) [b](<https://example.org/ก>)", rf"note: report\.md, {finding}: .*㊙ \(U\+3299\)", 0),
            ):
                with self.subTest(text=text):
                    report.write_text(original.replace("**Issue**: ", f"**Issue**: {text} ", 1), encoding="utf-8")
                    result = subprocess.run(command, capture_output=True, encoding="utf-8")
                    self.assertEqual(result.returncode, code)
                    self.assertRegex(result.stdout + result.stderr, place)
                    self.assertEqual(output.exists(), code == 0)

    def test_text_after_a_one_line_equation_keeps_its_format_in_the_reportlab_pdf(self) -> None:
        for equation in ("$$Y_t = C_t$$", "\\[Y_t = C_t\\]", "$$\nY_t = C_t\n$$"):
            with self.subTest(equation=equation), tempfile.TemporaryDirectory() as temporary:
                target = self.copy_fixture(temporary)
                report = target / "report.md"
                report.write_text(
                    report.read_text(encoding="utf-8")
                    + f"\n\n## Rendering check\n\n{equation}\n\n"
                    + "The **next** paragraph cites [a page](https://example.org/p\u00e4per).\n",
                    encoding="utf-8",
                )
                output = Path(temporary) / "equation.pdf"
                output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
                reader = PdfReader(output)
                text = " ".join(" ".join((page.extract_text() or "") for page in reader.pages).split())
                addresses = [
                    annotation.get_object()["/A"]["/URI"]
                    for page in reader.pages
                    for annotation in page.get("/Annots") or []
                    if "/URI" in annotation.get_object().get("/A", {})
                ]
                self.assertRegex(text, r"Y ?t = C ?t")
                self.assertNotIn("$$", text)
                self.assertIn("The next paragraph cites a page.", text)
                self.assertEqual(addresses, ["https://example.org/p%C3%A4per"])

    def test_cover_omits_internal_mode_audience_and_recommendation_cards(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            synthesis_path = target / "synthesis.json"
            synthesis = json.loads(synthesis_path.read_text(encoding="utf-8"))
            synthesis["review_posture"] = "weak_r_and_r"
            synthesis_path.write_text(json.dumps(synthesis, indent=2) + "\n", encoding="utf-8")
            output = Path(temporary) / "posture.pdf"
            output.write_bytes(MODULE.build_pdf(target, output, page_size="letter", font_dir=None))
            cover = PdfReader(output).pages[0].extract_text() or ""
            normalized_cover = " ".join(cover.split())
            self.assertIn("A Boundary Case in a Static Signaling Model", normalized_cover)
            self.assertIn("Referee Report", cover)
            for excluded in (
                "Weak R&R", "Economic Paper Review", "Full review",
                "Author revision", "Prepared for author revision",
            ):
                self.assertNotIn(excluded, cover)

    def test_legacy_title_fallback_prefers_title_page_prose_over_bare_hash_equation(self) -> None:
        markdown = (
            "<!-- PDF page 1 -->\n\n"
            "Imperfect Banking Competition and Macroeconomic\n"
            "Volatility: A DSGE Framework\n\n"
            "Author Name\n\n"
            "## Abstract\n\nText.\n\n"
            "#\n\nα_k [k -1] α_l\n"
        )
        self.assertEqual(
            MODULE._markdown_title(markdown),
            "Imperfect Banking Competition and Macroeconomic Volatility: A DSGE Framework",
        )
        self.assertIsNone(MODULE._markdown_title("#\n\nα_k [k -1] α_l\n"))

    def test_finalizer_builds_pdf_and_clean_nested_delivery(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            delivery_root = Path(temporary) / "review"
            target = delivery_root / "supporting"
            shutil.copytree(FIXTURE, target)
            result = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((target / "paper-review.pdf").is_file())
            self.assertTrue((delivery_root / "paper-review.pdf").is_file())
            self.assertTrue((delivery_root / "reports" / "referee-report.md").is_file())
            self.assertTrue((delivery_root / "reports" / "editing-comments.md").is_file())
            self.assertTrue((delivery_root / "reports" / "revision-plan.md").is_file())
            root_files = sorted(path.name for path in delivery_root.iterdir())
            self.assertEqual(root_files, ["README.md", "paper-review.pdf", "reports", "supporting"])
            self.assertFalse(any(path.name == ".DS_Store" for path in target.rglob("*")))

    def test_current_finalization_rejects_missing_generic_or_equation_titles(self) -> None:
        for invalid_title in (None, "Untitled manuscript", "α_k [k -1] α_l"):
            with self.subTest(invalid_title=invalid_title), tempfile.TemporaryDirectory() as temporary:
                target = self.copy_fixture(temporary)
                run_path = target / "run.json"
                run = json.loads(run_path.read_text(encoding="utf-8"))
                if invalid_title is None:
                    run.pop("paper_title", None)
                else:
                    run["paper_title"] = invalid_title
                run_path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, str(FINALIZER), str(target)],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("clean run.json.paper_title", result.stderr)

    def test_a_title_without_spaces_is_a_title(self) -> None:
        for title in ("数字金融与企业创新", "人口減少と地域経済", "환율 변동과 수출", "数字金融、信贷约束与企业创新：来自中国 A 股上市公司的证据"):
            self.assertEqual(MODULE._plausible_paper_title(f"# {title}"), title)
        for text in ("引言", "金融", "Results", "α_k [k -1] α_l"):
            self.assertIsNone(MODULE._plausible_paper_title(text), text)

    def test_clean_delivery_surfaces_round_progress_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary, "supporting")
            round_markdown = target / "evidence" / "round-reconciliation.md"
            round_markdown.write_text(
                "# What Changed Since the Prior Review\n\nOne issue remains active.\n",
                encoding="utf-8",
            )
            destination = Path(temporary) / "delivery"
            (destination / "reports").mkdir(parents=True)
            DELIVERY_MODULE.copy_reader_files(target, destination, b"%PDF synthetic")
            projected = destination / "reports" / "round-progress.md"
            self.assertEqual(projected.read_text(encoding="utf-8"), round_markdown.read_text(encoding="utf-8"))
            readme = (destination / "README.md").read_text(encoding="utf-8")
            self.assertIn("[Round progress](reports/round-progress.md)", readme)
            self.assertIn("prior-round progress", readme)

    def test_in_place_delivery_removes_safe_operating_system_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            delivery_root = Path(temporary) / "review"
            target = delivery_root / "supporting"
            shutil.copytree(FIXTURE, target)
            result = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            (delivery_root / ".DS_Store").write_bytes(b"metadata")
            (delivery_root / "reports" / "Thumbs.db").write_bytes(b"metadata")
            rebuilt = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(delivery_root), "--replace"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(rebuilt.returncode, 0, rebuilt.stderr)
            self.assertFalse((delivery_root / ".DS_Store").exists())
            self.assertFalse((delivery_root / "reports" / "Thumbs.db").exists())

    def test_in_place_delivery_rolls_back_managed_files_on_write_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            delivery_root = Path(temporary) / "review"
            target = delivery_root / "supporting"
            shutil.copytree(FIXTURE, target)
            result = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            readme = delivery_root / "README.md"
            pdf = delivery_root / "paper-review.pdf"
            readme.write_text("original reader landing page\n", encoding="utf-8")
            pdf.write_bytes(b"original reader PDF bytes")
            before = {readme: readme.read_bytes(), pdf: pdf.read_bytes()}
            with mock.patch.object(
                DELIVERY_MODULE,
                "atomic_write_text",
                side_effect=OSError("injected delivery write failure"),
            ):
                with self.assertRaisesRegex(OSError, "injected delivery write failure"):
                    DELIVERY_MODULE.create_delivery(target, delivery_root, replace=True)
            self.assertEqual(readme.read_bytes(), before[readme])
            self.assertEqual(pdf.read_bytes(), before[pdf])

    def test_structurally_invalid_signed_pdf_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            result = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            malformed = b"%PDF-1.7\nnot a real PDF\n%%EOF\n"
            (target / "paper-review.pdf").write_bytes(malformed)
            receipt_path = target / "finalization.json"
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            receipt["artifacts"]["paper-review.pdf"] = hashlib.sha256(malformed).hexdigest()
            receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            delivered = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(Path(temporary) / "reader")],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(delivered.returncode, 0)
            self.assertIn("structurally readable PDF", delivered.stderr)

    def test_external_delivery_requires_replace_and_keeps_canonical_support(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            finalized = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(finalized.returncode, 0, finalized.stderr)
            destination = Path(temporary) / "reader"
            first = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(destination)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            second = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(destination)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("--replace", second.stderr)
            replaced = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(destination), "--replace"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(replaced.returncode, 0, replaced.stderr)
            self.assertTrue((destination / "supporting" / "finalization.json").is_file())

    def test_external_delivery_renders_pdf_without_mutating_legacy_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            finalized = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(finalized.returncode, 0, finalized.stderr)
            receipt_path = target / "finalization.json"
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            receipt["artifacts"].pop("paper-review.pdf")
            receipt["artifacts"].pop("evidence/pdf-render-profile.json", None)
            receipt.pop("report_renderer", None)
            receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            (target / "paper-review.pdf").unlink()
            profile_path = target / "evidence" / "pdf-render-profile.json"
            if profile_path.exists():
                profile_path.unlink()
            original_receipt = receipt_path.read_bytes()

            destination = Path(temporary) / "reader"
            delivered = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(destination)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(delivered.returncode, 0, delivered.stderr)
            self.assertTrue((destination / "paper-review.pdf").read_bytes().startswith(b"%PDF-"))
            self.assertFalse((target / "paper-review.pdf").exists())
            self.assertEqual(receipt_path.read_bytes(), original_receipt)

    def test_delivery_rejects_ancestor_without_mutating_user_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary) / "user-folder"
            target = base / "canonical-review"
            base.mkdir()
            shutil.copytree(FIXTURE, target)
            finalized = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(finalized.returncode, 0, finalized.stderr)
            unrelated = base / "important-user-file.txt"
            unrelated.write_text("preserve me", encoding="utf-8")
            receipt_before = (target / "finalization.json").read_bytes()

            delivered = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(base), "--replace"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(delivered.returncode, 0)
            self.assertIn("must not contain", delivered.stderr)
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "preserve me")
            self.assertEqual((target / "finalization.json").read_bytes(), receipt_before)

    def test_quick_legacy_receipt_checks_without_pdf_migration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = self.copy_fixture(temporary)
            run_path = target / "run.json"
            run = json.loads(run_path.read_text(encoding="utf-8"))
            run["mode"] = "quick"
            run["requested_mode"] = "quick"
            run["delivered_mode"] = "quick"
            run["mode_transition"] = "none"
            run["transition_reason"] = None
            run["transition_source_review_id"] = None
            run["comment_policy"]["exhaustive"] = False
            run_path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
            (target / "evidence" / "coverage.json").unlink()
            (target / "evidence" / "coverage.md").unlink()
            manifest_path = target / "review-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["documents"] = [
                row
                for row in manifest["documents"]
                if row.get("path") != "evidence/coverage.md"
            ]
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            finalized = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(finalized.returncode, 0, finalized.stderr)
            receipt_path = target / "finalization.json"
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual(receipt["schema_version"], "0.2")
            receipt["artifacts"].pop("paper-review.pdf")
            receipt["artifacts"].pop("evidence/pdf-render-profile.json", None)
            receipt.pop("report_renderer", None)
            receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            (target / "paper-review.pdf").unlink()
            profile_path = target / "evidence" / "pdf-render-profile.json"
            if profile_path.exists():
                profile_path.unlink()

            checked = subprocess.run(
                [sys.executable, str(FINALIZER), str(target), "--check"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(checked.returncode, 0, checked.stderr)
            self.assertFalse((target / "paper-review.pdf").exists())

    def test_in_place_delivery_rejects_dirty_parent_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            delivery_root = Path(temporary) / "review"
            target = delivery_root / "supporting"
            shutil.copytree(FIXTURE, target)
            finalized = subprocess.run(
                [sys.executable, str(FINALIZER), str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(finalized.returncode, 0, finalized.stderr)
            unrelated = delivery_root / "important-user-file.txt"
            unrelated.write_text("preserve me", encoding="utf-8")
            obsolete = delivery_root / "reports" / "obsolete-report.md"
            obsolete.write_text("old output", encoding="utf-8")
            pdf_before = (delivery_root / "paper-review.pdf").read_bytes()

            rebuilt = subprocess.run(
                [sys.executable, str(DELIVERY), str(target), str(delivery_root), "--replace"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(rebuilt.returncode, 0)
            self.assertIn("unexpected root entries", rebuilt.stderr)
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "preserve me")
            self.assertEqual(obsolete.read_text(encoding="utf-8"), "old output")
            self.assertEqual((delivery_root / "paper-review.pdf").read_bytes(), pdf_before)

    HANDOFF_FILES = (
        "synthetic-valid-001-review-actions.json",
        "revision-tasks.json",
        "revision-tasks (1).json",
        "revision-agent-brief.md",
        "revision-response.json",
        "revision-response.template.json",
    )

    def finalize_here(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(FINALIZER), *arguments, "--renderer", "reportlab"],
            capture_output=True,
            text=True,
        )

    def test_saved_handoff_files_survive_the_next_finalization(self) -> None:
        # The delivery README tells the author to save these files in the folder.
        for separate in (False, True):
            with self.subTest(separate=separate), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary) / "review"
                target = Path(temporary) / "package" if separate else root / "supporting"
                shutil.copytree(FIXTURE, target)
                arguments = [str(target)] + (["--delivery-dir", str(root)] if separate else [])
                first = self.finalize_here(*arguments)
                self.assertEqual(first.returncode, 0, first.stderr)
                for name in self.HANDOFF_FILES:
                    (root / name).write_text(f"saved {name}\n", encoding="utf-8")
                ledger_path = target / "findings.json"
                ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
                ledger["findings"][0]["title"] = "The uniqueness claim fails when payoffs tie"
                ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
                second = self.finalize_here(*arguments)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertIn(
                    "The uniqueness claim fails when payoffs tie",
                    (root / "reports" / "referee-report.md").read_text(encoding="utf-8"),
                )
                for name in self.HANDOFF_FILES:
                    self.assertEqual(
                        (root / name).read_text(encoding="utf-8"), f"saved {name}\n"
                    )

    def test_an_unknown_delivery_entry_stops_finalization_before_it_changes_anything(self) -> None:
        # A separate delivery folder is replaced as a whole, so an unknown file
        # there would be deleted, not only left beside the new reports.
        def hashes(folder: Path) -> dict[str, str]:
            return {
                path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in folder.rglob("*") if path.is_file()
            }

        for separate in (False, True):
            for name in ("notes.txt", "reports/my-notes.md"):
                with self.subTest(separate=separate, name=name), tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary) / "review"
                    target = Path(temporary) / "package" if separate else root / "supporting"
                    shutil.copytree(FIXTURE, target)
                    unknown = root / name
                    unknown.parent.mkdir(parents=True, exist_ok=True)
                    unknown.write_text("mine\n", encoding="utf-8")
                    before = hashes(Path(temporary))
                    arguments = [str(target)] + (["--delivery-dir", str(root)] if separate else [])
                    result = self.finalize_here(*arguments)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(unknown.name, result.stderr)
                    self.assertEqual(hashes(Path(temporary)), before)


class OtherScriptTests(unittest.TestCase):
    """Text that ReportLab's own fonts and line breaks do not serve."""

    @classmethod
    def setUpClass(cls) -> None:
        MODULE.FONT_STATE = MODULE.register_fonts()
        cls.styles = MODULE.styles(MODULE.FONT_STATE)

    def paragraph(self, markdown: str, style: str = "body"):
        return MODULE.Paragraph(MODULE.inline_markup(markdown, MODULE.FONT_STATE), self.styles[style])

    def lines(self, paragraph, width: float) -> list[str]:
        paragraph.wrap(width, 10**6)
        return ["".join(word.text for word in line.words) for line in paragraph.blPara.lines]

    def build(self, report: str, title: str) -> PdfReader:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "review"
            shutil.copytree(FIXTURE, target)
            (target / "report.md").write_text(f"# Referee report\n\n{report}", encoding="utf-8")
            run = json.loads((target / "run.json").read_text(encoding="utf-8"))
            run["paper_title"] = title
            (target / "run.json").write_text(json.dumps(run), encoding="utf-8")
            data = MODULE.build_pdf(target, Path(temporary) / "out.pdf", page_size="letter", font_dir=None)
        return PdfReader(io.BytesIO(data))

    def test_every_supported_script_prints_in_every_part_of_the_pdf(self) -> None:
        for text in (
            "数字金融促进企业创新", "數位金融與企業創新", "金融政策ショックの分析", "디지털금융과기업혁신", "Επιτόκια",
            "Инвестиции", "Đầutư", "x≡y∝z∅‖∑≠≥→①β",
        ):
            with self.subTest(text=text):
                reader = self.build(
                    f"## {text}\n\n{text} and **{text}** and *{text}* and `{text}`.\n\n> {text}\n\n"
                    f"| **{text}** | A |\n|---|---|\n| {text} | B |\n\n```\n{text}\n```\n\n$$\n{text}\n$$\n", text,
                )
                pages = ["".join((page.extract_text() or "").split()) for page in reader.pages]
                self.assertIn(text, pages[0])
                self.assertIn(text, pages[1])
                self.assertEqual(pages[2].count(text), 10)
                self.assertEqual(reader.metadata.title, text)
                self.assertEqual(reader.outline[1][0].title, text)

    def test_text_that_vera_prints_is_left_to_reportlab(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            build = lambda: MODULE.build_pdf(  # noqa: E731
                FIXTURE, Path(temporary) / "out.pdf", page_size="letter", font_dir=None,
            )
            data = build()
            with mock.patch.object(MODULE, "Paragraph", MODULE.BaseParagraph), \
                    mock.patch.object(MODULE.tableofcontents, "Paragraph", MODULE.BaseParagraph):
                self.assertEqual(data, build())

    def test_a_character_that_vera_lists_without_a_glyph_takes_another_font(self) -> None:
        self.assertEqual(MODULE.font_runs("a≡b", "ERBody"), [("ERBody", "a"), ("ERDejaVu", "≡"), ("ERBody", "b")])
        self.assertEqual(MODULE.font_runs("企β", "ERBold"), [("ERDroidBold", "企"), ("ERDejaVuBold", "β")])
        self.assertEqual(MODULE.font_runs("企β", "ERItalic"), [("ERDroid", "企"), ("ERDejaVuItalic", "β")])

    def test_odd_characters_of_a_pdf_text_layer_become_ordinary_ones(self) -> None:
        self.assertEqual(MODULE._clean_text("𝛽 𝑌 𝟙 ⼯資 a\u2011b"), "β Y 𝟙 工資 a-b")

    def test_a_heading_prints_the_same_in_the_contents(self) -> None:
        reader = self.build("## Is the R&D and p<0.05 argument convincing?\n\nText.\n", "Trade and Growth")
        self.assertIn("Is the R&D and p<0.05 argument convincing?", reader.pages[1].extract_text())

    def test_lines_break_where_the_script_allows(self) -> None:
        text = (
            "本文发现，数字金融指数每提高一个标准差，**企业专利申请**增加12.5%（见表2）。The paper cites “数字金融”——"
            "and difference-in-differences……シャッター、ローカル・プロジェクション。디지털 금융의 계수는 0.052로 유의하다."
        )
        space = MODULE.pdfmetrics.stringWidth(" ", "ERBody", 9.4)
        for width in range(150, 500, 10):
            paragraph = self.paragraph(text)
            lines = self.lines(paragraph, width)
            with self.subTest(width=width):
                self.assertEqual("".join(lines), text.replace("*", ""))
                for before, after in zip(lines, lines[1:]):
                    self.assertTrue(before[-1] == " " or MODULE.may_break(before[-1], after[0]), before + "|" + after)
                for line, written in zip(paragraph.blPara.lines, lines):
                    self.assertLessEqual(line.currentWidth - space * written.endswith(" "), width)

    def test_a_divided_paragraph_keeps_its_text_and_its_lines(self) -> None:
        text = "The first lines of this paragraph are in English only. " * 3 + "数字金融指数每提高一个标准差，企业专利申请增加。" * 4
        whole = self.lines(self.paragraph(text), 200)
        for count in range(2, len(whole) - 1):
            paragraph = self.paragraph(text)
            paragraph.wrap(200, 10**6)
            parts = paragraph.split(200, count * self.styles["body"].leading)
            with self.subTest(lines=count):
                self.assertEqual("".join(part.getPlainText() for part in parts), text)
                self.assertEqual([line for part in parts for line in self.lines(part, 200)], whole)

    def test_lines_of_a_passage_join_as_their_script_wants(self) -> None:
        reader = self.build(
            "## Check\n\n数字金融对企业\n创新的影响\n\n> 每提高一个\n> 标准差\n\n> labor\n> market\n", "Trade and Growth",
        )
        text = reader.pages[2].extract_text()
        for joined in ("数字金融对企业创新的影响", "每提高一个标准差", "labor market"):
            self.assertIn(joined, text)

    def test_code_in_another_script_keeps_its_spaces_and_stays_on_the_page(self) -> None:
        block = MODULE.code_block("if x:\n    企业" + "数字金融" * 30, self.styles["code"])
        lines = self.lines(block, 500)
        self.assertEqual(lines[0], "if x:")
        self.assertTrue(lines[1].startswith("\u00a0" * 4 + "企业"))
        self.assertGreater(len(lines), 2)
        for line in self.lines(MODULE.code_block("β = coefficient * " * 12, self.styles["code"]), 500):
            self.assertRegex(line, r"^\S.*(=|coefficient|\*) ?$")
        self.assertIsInstance(MODULE.code_block("if x:", self.styles["code"]), MODULE.Preformatted)

    def test_a_formula_prints_as_one_and_a_complex_one_as_typed(self) -> None:
        self.assertEqual(MODULE.inline_markup("If $\\rho<1$, then", MODULE.FONT_STATE), "If <i>ρ</i> &lt; 1, then")
        self.assertEqual(MODULE.inline_markup("$\\frac{a}{b}$", MODULE.FONT_STATE), "$\\frac{a}{b}$")
        reader = self.build("## The bound $10^6$ is wrong\n\n$$\\sum_i x_i$$\n", "Trade and Growth")
        # "10^6" must not become "106" where nothing can be raised.
        self.assertEqual(reader.outline[1][-1].title if isinstance(reader.outline[1], list) else "", "The bound 10^6 is wrong")
        self.assertIn("$$\\sum_i x_i$$", reader.pages[2].extract_text())
        heading = MODULE.heading_paragraph("Dynamics $x_{t+1} \\ne x_t+1$", 2, self.styles, include_in_toc=True)
        self.assertEqual(heading._outline_text, "Dynamics x_{t+1} ≠ x_t + 1")
        # Without its end, a formula does not take in the text that follows.
        text = "".join(page.extract_text() for page in self.build("## A\n\n$$x=2\n\nThe sign is wrong.\n", "Trade").pages)
        self.assertIn("The sign is wrong.", text)

    def test_letters_that_would_look_the_same_stay_as_typed(self) -> None:
        for formula, alone, in_bold in (
            ("\\mathbf{x} \\ne x", True, False), ("\\mathbf{X} \\ne \\boldsymbol{X}", False, False), ("\\mathbf{X}\\beta", True, True),
            ("\\text{E} \\ne E", True, False), ("Y_t = C_t", True, True),
        ):
            for text, shown in ((f"${formula}$", alone), (f"**${formula}$**", in_bold)):
                with self.subTest(text=text):
                    self.assertEqual("$" not in MODULE.inline_markup(text, MODULE.FONT_STATE), shown)

    def test_two_letters_that_a_formula_tells_apart_stay_apart(self) -> None:
        for text, markup in (("𝒳 ≠ X", "<i>X</i> ≠ X"), ("𝐱 and 𝑥", "<b>x</b> and <i>x</i>"), ("a \U0001d455", "a \U0001d455"), ("`𝑥`", '<font name="ERMono">x</font>')):
            self.assertEqual(MODULE.inline_markup(text, MODULE.FONT_STATE).replace(MODULE.FONT_STATE.mono, "ERMono"), markup)

    def test_a_quotation_is_upright(self) -> None:
        self.assertEqual(self.styles["quote"].fontName, MODULE.FONT_STATE.body)

    def test_the_comma_stands_where_the_language_wants_it(self) -> None:
        for left, font in ((True, "ERComma"), (False, "ERDroid")):
            with mock.patch.object(MODULE, "COMMA_ON_THE_LEFT", left):
                self.assertEqual(MODULE.font_runs("增长，", "ERBody"), [("ERDroid", "增长"), (font, "，")] if left else [(font, "增长，")])
                self.assertEqual(MODULE.font_runs("，", "ERBold"), [(f"{font}Bold", "，")])
        for text, left in (("数字金融，创新", True), ("賃金，雇用のデータ", True), ("數位金融，創新", False)):
            self.build(f"## {text}\n\n> {text}\n", text)
            self.assertEqual(MODULE.COMMA_ON_THE_LEFT, left, text)
        self.build("## Check\n\nText.\n", "Trade and Growth")

    def test_only_bold_text_is_outlined(self) -> None:
        for markdown, outlined in (("**企业** and 创新", 1), ("企业 and **bold**", 0)):
            canvas = Canvas(io.BytesIO(), pageCompression=0)
            paragraph = self.paragraph(markdown)
            paragraph.wrapOn(canvas, 300, 300)
            paragraph.drawOn(canvas, 0, 0)
            page = "".join(canvas._code)
            self.assertEqual(page.count(" 2 Tr"), outlined)
            self.assertEqual(page.count("0 Tr"), outlined)
            # The outline has the color of the text.
            colors = [re.findall(rf"(\S+ \S+ \S+) {operator}\b", page) for operator in ("rg", "RG")]
            self.assertEqual(colors[1], colors[0][:outlined])


if __name__ == "__main__":
    unittest.main()
