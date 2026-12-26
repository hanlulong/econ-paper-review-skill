#!/usr/bin/env python3
"""Finalize or check an econ-review v0.4 package as one fail-closed transaction."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from east_asian import (  # noqa: E402
    has_east_asian,
    mostly_east_asian,
    one_line,
    running_text,
    title_problem,
    word_count,
)
from safe_io import (  # noqa: E402
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_text,
    canonical_portable_path,
    is_link_or_junction,
    safe_read_bytes,
    sha256_bytes,
    strict_json_load,
)
import skill_version  # noqa: E402
from generate_fix_plan import (  # noqa: E402
    active_findings,
    combined_action,
    reject_generic_plan_text,
)
from generate_reports import (  # noqa: E402
    active_rows,
    assert_author_facing_markdown_safe,
    closes_on_contrast,
    detail_block,
    repair_overlap,
)
from round_reconciliation import printed_writing_audit, rejection_grounds, set_aside_comments  # noqa: E402
from trust_spine import pdf_sources, validate_pdf_ingestions  # noqa: E402
from validate_review import crash_errors, unusable_file_errors, validate_review  # noqa: E402
from review_timing import STATE_NAME as TIMING_STATE_NAME, finish_delivery_for_finalizer  # noqa: E402


SCRIPT_DIR = Path(__file__).resolve().parent
GENERATORS = (
    SCRIPT_DIR / "generate_verification.py",
    SCRIPT_DIR / "generate_sources.py",
    SCRIPT_DIR / "generate_coverage.py",
    SCRIPT_DIR / "round_reconciliation.py",
    SCRIPT_DIR / "generate_reports.py",
    SCRIPT_DIR / "generate_fix_plan.py",
    SCRIPT_DIR / "generate_pdf_report.py",
)
# What each generator writes. Finalization makes these files, so preflight never
# asks for one, and does not judge one that its generator could not write.
GENERATED_FILES = {
    "generate_verification.py": ("evidence/verification.md",),
    "generate_sources.py": ("evidence/sources.md",),
    "generate_coverage.py": ("evidence/coverage.md",),
    "round_reconciliation.py": ("evidence/round-reconciliation.md",),
    "generate_reports.py": ("review-manifest.json", "README.md", "report.md", "editing-comments.md"),
    "generate_fix_plan.py": ("fix-plan.md",),
}
REPORT_RENDERERS = ("auto", "reportlab", "latexmk-lualatex", "lualatex", "tectonic")


def copy_or_link(source: str, destination: str) -> str:
    """Hard-link immutable staging inputs when possible, with a Windows-safe copy fallback.

    Every generated artifact is replaced atomically inside the staging tree, so
    linking the initial bytes cannot mutate the canonical package.
    """

    try:
        os.link(source, destination)
    except OSError:
        return shutil.copy2(source, destination)
    return destination


def load_object(path: Path) -> dict[str, Any]:
    value = strict_json_load(path)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain an object")
    return value


def reject_symlinks(root: Path) -> None:
    if is_link_or_junction(root) or not root.is_dir():
        raise ValueError("review directory must be a real directory")
    for directory, names, files in os.walk(root, followlinks=False):
        base = Path(directory)
        for name in names + files:
            path = base / name
            if is_link_or_junction(path):
                raise ValueError(
                    f"review packages may not contain links or junctions: {path.relative_to(root)}"
                )


def generator_commands(
    review_dir: Path, run: dict[str, Any], *, check: bool, renderer: str,
) -> Iterator[tuple[Path, list[str]]]:
    for script in GENERATORS:
        if script.name == "generate_coverage.py" and run.get("mode") != "full":
            continue
        if script.name == "round_reconciliation.py":
            if run.get("prior_round") is None:
                continue
            command = [sys.executable, str(script), str(review_dir)]
            if not check:
                command.append("--write")
        else:
            command = [sys.executable, str(script), str(review_dir)]
            if script.name == "generate_pdf_report.py":
                command.extend(["--renderer", renderer])
            if check:
                command.append("--check")
        yield script, command


def run_generators(review_dir: Path, *, check: bool, renderer: str = "auto") -> None:
    run = load_object(review_dir / "run.json")
    for script, command in generator_commands(review_dir, run, check=check, renderer=renderer):
        result = subprocess.run(
            command,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip()
            raise ValueError(f"{script.name} failed: {detail}")
        if not check:  # Such as characters that the fonts of the PDF lack.
            for line in result.stdout.splitlines():
                if line.startswith("note: "):
                    print(line, flush=True)


def artifact_hashes(review_dir: Path) -> dict[str, str]:
    excluded_root = {"finalization.json", "review-actions.json"}
    artifacts: dict[str, str] = {}
    folded_paths: dict[str, str] = {}
    for path in sorted(review_dir.rglob("*")):
        if not path.is_file() or path.name == ".DS_Store":
            continue
        relative = canonical_portable_path(path.relative_to(review_dir).as_posix())
        if relative in excluded_root:
            continue
        folded = relative.casefold()
        if folded in folded_paths:
            raise ValueError(
                "review package contains case-ambiguous artifact paths: "
                f"{folded_paths[folded]}, {relative}"
            )
        folded_paths[folded] = relative
        artifacts[relative] = sha256_bytes(safe_read_bytes(review_dir, relative))
    return artifacts


def uses_current_generators(review_dir: Path, run: dict[str, Any]) -> bool:
    """Return whether the installed deterministic renderers created a receipt.

    Immutable v0.4 receipt-v0.1 packages and full receipt-v0.2 packages retain
    their original generated bytes. Their receipt hashes remain verifiable,
    but replaying a newer renderer would incorrectly demand a migration. The
    same holds for a package that another skill version finalized: its wording
    is the wording of that version, and the receipt hashes show it is intact.
    """
    path = review_dir / "finalization.json"
    if not path.exists():
        return True
    if skill_version.keeps_earlier_wording(review_dir, run):
        return False
    try:
        value = load_object(path)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return True
    version = value.get("schema_version")
    if version == "0.1":
        return False
    if version in {"0.2", "0.3"}:
        artifacts = value.get("artifacts")
        if isinstance(artifacts, dict) and "paper-review.pdf" not in artifacts:
            # Receipt-v0.2/v0.3 packages finalized before PDF delivery retain their
            # original generated bytes and remain verifiable without migration.
            return False
    if version == "0.2" and run.get("mode") == "full":
        return False
    return True


def receipt(review_dir: Path, run: dict[str, Any]) -> dict[str, Any]:
    gates = [
        "source_integrity",
        "structured_verification",
        "report_generation",
        "fix_plan_generation",
        "contract_validation",
    ]
    if run.get("mode") == "full":
        gates[2:2] = ["structured_audit_v02", "burden_coverage_v02"]
    source_manifest = load_object(review_dir / "evidence" / "source-manifest.json")
    if pdf_sources(source_manifest):
        gates.insert(1, "source_ingestion")
    selected_renderer = selected_report_renderer(review_dir)
    return {
        # Receipt v0.3 specifically certifies the full-review burden-coverage
        # guarantee. Quick reviews retain v0.2 because they do not carry that
        # artifact or gate.
        "schema_version": "0.3" if run.get("mode") == "full" else "0.2",
        "review_id": run["review_id"],
        "contract_version": "0.4",
        "report_renderer": selected_renderer,
        "artifacts": artifact_hashes(review_dir),
        "gates": gates,
    }


def selected_report_renderer(review_dir: Path) -> str:
    """Read the renderer actually selected for the canonical report PDF."""

    profile_path = review_dir / "evidence" / "pdf-render-profile.json"
    if profile_path.is_file():
        profile = load_object(profile_path)
        selected_renderer = profile.get("renderer")
        if selected_renderer not in REPORT_RENDERERS[2:]:
            raise ValueError("PDF render profile names an unsupported renderer")
        return str(selected_renderer)
    return "reportlab"


def synchronize_renderer_provenance(review_dir: Path) -> dict[str, Any]:
    """Persist the backend and skill version in run provenance before receipt hashing."""

    run = load_object(review_dir / "run.json")
    provenance = run.get("provenance")
    if not isinstance(provenance, dict):
        raise ValueError("run.json.provenance must be an object before finalization")
    provenance["renderer"] = selected_report_renderer(review_dir)
    versions = provenance.get("package_versions")
    provenance["package_versions"] = {
        **(versions if isinstance(versions, dict) else {}),
        skill_version.PACKAGE_NAME: skill_version.SKILL_VERSION,
    }
    atomic_write_json(review_dir, "run.json", run)
    return run


def recorded_renderer(review_dir: Path) -> str | None:
    """Return a finalized package's renderer for deterministic auto replay."""

    finalization_path = review_dir / "finalization.json"
    if not finalization_path.is_file():
        return None
    try:
        renderer = load_object(finalization_path).get("report_renderer")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return None
    return str(renderer) if renderer in REPORT_RENDERERS[1:] else None


def readiness_errors(review_dir: Path, run: dict[str, Any], ledger: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if run.get("schema_version") != "0.4" or ledger.get("schema_version") != "0.4":
        errors.append("finalization requires matching v0.4 run and findings contracts")
    if run.get("schema_version") == "0.4":
        raw_title = run.get("paper_title")
        title = raw_title.strip() if isinstance(raw_title, str) else ""
        generic = title.casefold() in {
            "untitled manuscript", "manuscript", "paper", "source",
            "original", "referee report", "paper review",
        }
        extraction_artifact = (
            title.startswith(("#", "$", "\\[", "\\("))
            or "<!--" in title
            or "pdf page" in title.casefold()
        )
        if generic or extraction_artifact or title_problem(title):
            errors.append(
                "v0.4 finalization requires a clean run.json.paper_title; "
                "verify it from the manuscript title page"
            )
    if run.get("schema_version") == "0.4" and run.get("mode") == "full":
        comment_policy = run.get("comment_policy")
        if not isinstance(comment_policy, dict):
            errors.append("v0.4 full finalization requires run.json.comment_policy")
        else:
            if comment_policy.get("maximum") is not None:
                errors.append(
                    "v0.4 full finalization requires the legacy comment_policy.maximum to be null"
                )
            if comment_policy.get("substance_maximum") != 100:
                errors.append(
                    "v0.4 full finalization requires comment_policy.substance_maximum 100"
                )
            if comment_policy.get("writing_maximum") != 30:
                errors.append(
                    "v0.4 full finalization requires comment_policy.writing_maximum 30"
                )
        required_component_versions = {
            "evidence/candidates.json": "0.1",
            "evidence/claims.json": "0.2",
            "evidence/analytical-audit.json": "0.2",
            "evidence/external-sources.json": "0.4",
            "evidence/coverage.json": "0.2",
            "evidence/writing.json": "0.4",
        }
        for relative, required_version in required_component_versions.items():
            try:
                component = load_object(review_dir / relative)
            except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
                errors.append(f"cannot validate {relative} contract: {exc}")
                continue
            if component.get("schema_version") != required_version:
                errors.append(
                    f"v0.4 full finalization requires {relative} schema_version {required_version}"
                )
        requested_addons = run.get("requested_addons")
        if not isinstance(requested_addons, list):
            errors.append(
                "v0.4 full finalization requires run.json.requested_addons (use [] when none were requested)"
            )
        try:
            figures = load_object(review_dir / "evidence/figures.json")
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            errors.append(f"cannot validate evidence/figures.json contract: {exc}")
        else:
            if figures.get("figures") and figures.get("schema_version") != "0.2":
                errors.append(
                    "v0.4 full finalization with figures requires evidence/figures.json schema_version 0.2"
                )
        try:
            tables = load_object(review_dir / "evidence/tables.json")
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            errors.append(f"cannot validate evidence/tables.json contract: {exc}")
        else:
            if tables.get("tables") and tables.get("schema_version") != "0.2":
                errors.append(
                    "v0.4 full finalization with tables requires evidence/tables.json schema_version 0.2"
                )
    stages = run.get("stage_status")
    stages = stages if isinstance(stages, dict) else {}
    if stages.get("verification") != "passed":
        errors.append(
            f"stage_status.verification is {stages.get('verification')!r}; it must read 'passed' in quick "
            "and full mode. Check the active findings and the opening against the sources, then record it. "
            "The finalizer sets verification_passed from it"
        )
    errors.extend(
        f"stage_status.{name} is {value!r}; it must read passed, bounded, or not_applicable"
        for name, value in stages.items()
        if name != "verification" and value not in {"passed", "bounded", "not_applicable"}
    )
    for finding in ledger.get("findings", []):
        if not isinstance(finding, dict) or finding.get("status") in {"dismissed", "resolved"}:
            continue
        if finding.get("severity") in {"critical", "major", "minor", "info"} and finding.get("verification") != "passed":
            errors.append(f"finding {finding.get('id')} has not passed verification")
    try:
        source_manifest = load_object(review_dir / "evidence" / "source-manifest.json")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        errors.append(f"cannot validate source ingestion readiness: {exc}")
    else:
        errors.extend(
            validate_pdf_ingestions(
                review_dir,
                source_manifest,
                run.get("review_id"),
                require_ready=True,
                require_canonical_paths=True,
            )
        )
    return errors


def check(review_dir: Path, *, renderer: str = "auto") -> list[str]:
    try:
        reject_symlinks(review_dir)
        run = load_object(review_dir / "run.json")
        if uses_current_generators(review_dir, run):
            if renderer == "auto":
                renderer = recorded_renderer(review_dir) or renderer
            run_generators(review_dir, check=True, renderer=renderer)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return [str(exc)]
    return validate_review(review_dir)


def mark_complete(run: dict[str, Any], ledger: dict[str, Any]) -> None:
    """Set the run facts that finalization itself establishes.

    Finalization performs the delivery stage, so the reviewer need not claim it
    beforehand. ``verification_passed`` follows from the recorded verification
    stage and the verified findings; validation then checks the records.
    """

    run["status"] = "complete"
    stages = run.get("stage_status")
    if not isinstance(stages, dict):
        return
    stages["delivery"] = "passed"
    findings = ledger.get("findings")
    if stages.get("verification") == "passed" and isinstance(findings, list) and all(
        finding.get("verification") == "passed"
        for finding in findings
        if isinstance(finding, dict) and finding.get("status") not in {"dismissed", "resolved"}
    ):
        run["verification_passed"] = True


def comment_errors(ledger: dict[str, Any]) -> list[str]:
    """Name every finding that cannot be written as a comment or a plan item.

    A generator stops at its first problem. This looks at each finding.
    """

    errors: list[str] = []

    def attempt(row: dict[str, Any], action: Callable[[], Any]) -> None:
        name = f"finding {row.get('id')}"
        try:
            action()
        except Exception as exc:
            errors.append(str(exc) if str(row.get("id")) in str(exc) else f"{name}: {exc}")

    for channel in ("substance", "writing"):
        for number, row in enumerate(active_rows(ledger, channel), start=1):
            attempt(row, lambda: assert_author_facing_markdown_safe(
                detail_block(number, row), f"finding {row.get('id')}",
            ))
    for row in active_findings(ledger):
        attempt(row, lambda: reject_generic_plan_text(row))
        attempt(row, lambda: combined_action(
            row["fix"], str(row.get("id")), row.get("minimum_repair"),
        ))
    return errors


def wording_notes(review_dir: Path) -> list[str]:
    """Point to wording that reads badly. A note never stops finalization."""

    notes: list[str] = []
    try:
        ledger = load_object(review_dir / "findings.json")
        for channel in ("substance", "writing"):
            for row in active_rows(ledger, channel):
                notes.extend(f"{row.get('id')}: {note}" for note in repair_overlap(row))
        comments = active_rows(ledger, "substance") + active_rows(ledger, "writing")
        refrain = [str(row.get("id")) for row in comments if closes_on_contrast(row)]
        if len(refrain) >= 3 and 5 * len(refrain) >= len(comments):
            notes.append(
                f"{len(refrain)} of {len(comments)} comments close the Concern with the same pattern, "
                f"\"it shows X; it does not show Y\" ({', '.join(refrain)}); keep it only where "
                "the limit changes what the author should do"
            )
        run = load_object(review_dir / "run.json")
        set_aside = set_aside_comments(review_dir, run)
        notes.extend(posture_notes(
            run, load_object(review_dir / "synthesis.json"),
            ledger.get("findings") or [], set_aside.values(),
        ))
        writing, external = (
            load_object(path) if path.is_file() else {}
            for path in (review_dir / "evidence/writing.json", review_dir / "evidence/external-sources.json")
        )
        notes.extend(replacement_notes(comments, printed_writing_audit(writing, set_aside)))
        for claim in (external.get("frontier_audit") or {}).get("claim_assessments") or []:
            cited = claim.get("finding_ids") or []
            hidden = [value for value in cited if value in set_aside]
            if hidden and len(hidden) < len(cited):
                notes.append(
                    f"literature claim {claim.get('id')} names {', '.join(hidden)}, which the author set aside, and "
                    "an open comment, so the report still prints its requests; leave in recommended_change only "
                    "what the open comment asks for"
                )
    except (AttributeError, OSError, TypeError, ValueError):
        pass  # The preflight errors name what cannot be read.
    return notes


def replacement_notes(comments: list[dict[str, Any]], writing: dict[str, Any]) -> list[str]:
    """Point to a new text that is not in the paper's language, and to a passage with two different new texts."""

    def plain(text: Any) -> str:
        return running_text(str(text or "").replace("$", "").replace("−", "-")).casefold()

    patches = [(row.get("id"), (row.get("fix") or {}).get("patch") or {}) for row in comments]
    offers = [(finding_id, patch.get("before"), patch.get("after")) for finding_id, patch in patches]
    offers += [
        ("/".join(row.get("finding_ids") or [str(row.get("id"))]), place.get("quote"), place.get("correction"))
        for row in writing.get("mechanics") or [] for place in row.get("occurrences") or []
    ]
    notes = [
        f"{first}: the replacement for '{one_line(before)[:80]}' is in English; write it in the language of the paper"
        for first, before, after in offers
        if isinstance(before, str) and isinstance(after, str) and mostly_east_asian(before)
        and not has_east_asian(after) and re.search(r"[A-Za-z]{2,} [A-Za-z]{2,}", after)
    ]
    for index, (first, before, after) in enumerate(offers):
        for second, other_before, other_after in offers[index + 1:]:
            (short, short_after), (long, long_after) = sorted(
                ((plain(before), plain(after)), (plain(other_before), plain(other_after))),
                key=lambda pair: len(pair[0]),
            )
            # A shorter excerpt could stand in several places of the manuscript.
            if word_count(short) < 3 or short not in long:
                continue
            if (short_after != long_after) if short == long else (short_after not in long_after):
                passage = one_line(str(before if plain(before) == short else other_before))
                notes.append(
                    f"{first if first == second else f'{first} and {second}'}: the review offers two different "
                    f"texts for '{passage if len(passage) <= 80 else passage[:77] + '...'}'; keep one"
                )
    return list(dict.fromkeys(notes))


def posture_notes(
    run: dict[str, Any], synthesis: dict[str, Any],
    findings: Iterable[dict[str, Any]] = (), set_aside: Iterable[dict[str, Any]] = (),
) -> list[str]:
    """Point to a recommendation that its own grounds may not support."""

    posture = synthesis.get("review_posture")
    weighty, set_aside = {"critical", "major"}, list(set_aside)
    if posture == "accept" and any(row.get("severity") in weighty for row in set_aside):
        return [
            "synthesis recommends Accept, but the author set aside a critical or major comment; if the paper still "
            "has that problem, say in posture_rationale why the recommendation holds, or change it"
        ]
    severities = {row.get("id"): row.get("severity") for row in findings}
    grounds = {
        severities.get(finding_id) for row in synthesis.get("principal_concerns") or []
        for finding_id in row.get("finding_ids") or []
    }
    if posture == "reject" and grounds and not grounds & weighty and not rejection_grounds(synthesis, set_aside):
        return [
            "synthesis recommends Reject, but no comment behind its principal concerns is critical or major; "
            "correct the severities or the recommendation"
        ]
    repairs = {row.get("repairability") for row in synthesis.get("principal_concerns") or []}
    if posture == "reject" and repairs and repairs <= {"within_current_design", "claim_narrowing"}:
        return [
            "synthesis recommends Reject, but every principal concern can be repaired within the paper; "
            "state in posture_rationale which ground for Reject applies, or recommend a revision"
        ]
    venue = (run.get("target") or {}).get("venue")
    if posture == "not_assessed" and isinstance(venue, str) and venue.strip():
        return [f"the review names {venue.strip()} as its target but records no recommendation; say why, or give one"]
    return []


def document_errors(review_dir: Path, renderer: str, unwritten: set[str]) -> list[str]:
    """Name each part of the reader documents that the PDF generator would refuse."""

    from generate_pdf_report import DOCUMENT_ROLES, _latex_is_available
    from latex_pdf_renderer import (
        LatexRenderError, document_sections, markdown_to_latex, select_healthy_renderer,
    )

    tex = renderer != "reportlab" and _latex_is_available(renderer)
    manifest = "review-manifest.json"
    # A file that the manifest does not list, such as one left by an earlier
    # release, is not printed.
    listed = set(DOCUMENT_ROLES) if manifest in unwritten else {
        row.get("path") for row in load_object(review_dir / manifest).get("documents", [])
    }
    exposed: list[str] = []
    refused: list[str] = []
    for relative, role in DOCUMENT_ROLES.items():
        if relative not in listed or relative in unwritten or not (review_dir / relative).is_file():
            continue
        document = (review_dir / relative).read_text(encoding="utf-8")
        for place, section in document_sections(document):
            where = f"{relative}, {place}" if place else relative
            try:
                assert_author_facing_markdown_safe(section, where)
            except ValueError as exc:
                exposed.append(str(exc))
            if tex:
                try:
                    markdown_to_latex(section, role=role)
                except LatexRenderError as exc:
                    refused.append(f"{where}: {exc}")
    if refused and renderer == "auto" and select_healthy_renderer()[0] is None:
        refused = []  # ReportLab will write the PDF, and it accepts this text.
    return exposed + refused


def generate_for_preflight(
    staged: Path, run: dict[str, Any], ledger: dict[str, Any], renderer: str,
    *, trial_pdf: bool, notes: list[str],
) -> tuple[list[str], set[str]]:
    """Write every generated file; return the errors and the files not written.

    A trial PDF, written outside the package, shows layout problems. Its
    remarks go to *notes*.
    """

    errors: list[str] = []
    unwritten: set[str] = set()
    for script, command in generator_commands(staged, run, check=False, renderer=renderer):
        writes_pdf = script.name not in GENERATED_FILES
        if writes_pdf:
            refused = document_errors(staged, renderer, unwritten)
            errors.extend(refused)
            if refused or unwritten or not trial_pdf:
                continue
            command = [*command, "--output", str(staged.parent / "trial.pdf")]
        result = subprocess.run(
            command, capture_output=True, encoding="utf-8", errors="replace",
        )
        if not result.returncode:
            if writes_pdf:
                notes.extend(
                    line.removeprefix("note: ") for line in result.stdout.splitlines()
                    if line.startswith("note: ")
                )
            continue
        unwritten.update(GENERATED_FILES.get(script.name, ()))
        detail = result.stderr.strip() or result.stdout.strip()
        if "Traceback (most recent call last)" in detail:
            detail = detail.splitlines()[-1]
        if writes_pdf and "\n- " in detail:
            errors.extend(line[2:] for line in detail.splitlines() if line.startswith("- "))
        elif script.name == "round_reconciliation.py":
            # It lists its problems one to a line, as the validator does. The
            # reports only need its file to exist.
            errors.extend(line.removeprefix("- ") for line in detail.splitlines()[1:] or [detail])
            atomic_write_text(staged, "evidence/round-reconciliation.md", "unwritten\n")
        else:
            errors.append(f"{script.name} failed: {detail}")
    if unwritten & {"report.md", "fix-plan.md"}:
        located = comment_errors(ledger)
        errors = located + [
            error for error in errors if not any(comment in error for comment in located)
        ]
    for relative in unwritten:
        (staged / relative).unlink(missing_ok=True)
    return errors, unwritten


def only_reports_missing(error: str, relative: str) -> bool:
    """Say whether an error says no more than that a generated file is absent."""

    if error.startswith((f"cannot read {relative}", f"{relative} is required")):
        return True
    return error.endswith(relative) and error.startswith((
        "missing required file: ",
        "complete run missing audit artifact: ",
        "review-manifest.json documents[",
    ))


# What tells two reports of one problem apart: an ID, a number, or a name.
NAME_IN_ERROR = re.compile(
    r"\w+(?:-\w+)+|(?<![\w.])\d+(?:\.\d+)?(?!\w)|(?<=\.)\d+(?=[.:])"
    r"|(?<=\breader-map )\S+|(?<=\bcandidate )'[^']+'"
)


def group_errors(errors: list[str]) -> list[str]:
    """State a problem that recurs three times or more once, with the first places.

    Two lines are the same problem when only the names in them differ.
    """

    groups: dict[str, list[str]] = {}
    for error in errors:
        kind = re.sub(r"\*(?:(?:, |; )\*)+", "*", NAME_IN_ERROR.sub("*", error))
        groups.setdefault(kind, []).append(error)
    lines: list[str] = []
    for group in groups.values():
        if len(group) < 3:
            lines.extend(group)
            continue
        # The first word whose name differs says where each one is.
        words = [
            [
                (error[:name.start()].rpartition(" ")[2] + error[name.start():].partition(" ")[0]).strip(",;:")
                for name in NAME_IN_ERROR.finditer(error)
            ]
            for error in group
        ]
        differing = next((column for column in zip(*words) if len(set(column)) > 1), ())
        places = list(dict.fromkeys(differing))[1:]
        shown = ": " + ", ".join(places[:4]) + (", ..." if len(places) > 4 else "") if places else ""
        lines.append(f"{group[0]}\n  ({len(group) - 1} more of the same kind{shown})")
    if len(lines) == len(errors):
        return errors
    return [f"{len(errors)} problems of {len(groups)} kinds; --all-errors lists each one", *lines]


def completion_preflight(
    review_dir: Path, *, renderer: str = "auto", finalizing: bool = False,
    notes: list[str] | None = None,
) -> list[str]:
    """Return every reason why finalization would fail, without changing the package.

    The whole finalization runs on a temporary copy, so problems in the
    ledgers, in the prose, in the files that generators write, in the PDF
    layout, and in the timing record are reported together. Structured errors
    come first. The receipt is the one file that may be missing. Remarks that
    stop nothing are added to *notes*.
    """

    try:
        reject_symlinks(review_dir)
        run = load_object(review_dir / "run.json")
        ledger = load_object(review_dir / "findings.json")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return [str(exc)]
    mark_complete(run, ledger)
    with tempfile.TemporaryDirectory(prefix="econ-review-preflight-") as temporary:
        staged = Path(temporary).resolve() / "review"
        shutil.copytree(review_dir, staged, copy_function=copy_or_link)
        # The receipt and the renderer profile describe an earlier finalization.
        for relative in ("finalization.json", "evidence/pdf-render-profile.json"):
            (staged / relative).unlink(missing_ok=True)
        atomic_write_json(staged, "run.json", run)
        try:
            structured = readiness_errors(staged, run, ledger)
        except Exception as exc:
            structured = crash_errors(staged, exc)
        generation, unwritten = [], set()
        try:
            generation, unwritten = generate_for_preflight(
                staged, run, ledger, renderer,
                # Finalization writes the real PDF next.
                trial_pdf=not finalizing, notes=[] if notes is None else notes,
            )
        except Exception as exc:
            structured.extend(crash_errors(staged, exc))
        ledger_errors = validate_review(staged, strict_complete=True)
        if unusable_file_errors(ledger_errors):
            errors = ledger_errors  # Everything else follows from the unusable file.
        else:
            errors = structured + ledger_errors + generation + validate_review(staged)
        try:
            finish_delivery_for_finalizer(staged)
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            errors.append(str(exc))
        errors = [error.replace(str(staged), str(review_dir)) for error in errors]
    # The readiness errors name the open stage or finding behind the second one.
    implied = {
        f"missing required file: {review_dir / 'finalization.json'}",
        "complete run requires verification_passed=true",
    }
    return [
        error for error in dict.fromkeys(errors)
        if error not in implied
        and not any(only_reports_missing(error, relative) for relative in unwritten)
    ]


def earlier_release_note(review_dir: Path) -> str | None:
    """Explain why a review that an earlier release finalized may have new problems."""

    try:
        run = load_object(review_dir / "run.json")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return None
    if (
        not (review_dir / "finalization.json").is_file()
        or skill_version.recorded_skill_version(run) == skill_version.SKILL_VERSION
    ):
        return None
    return (
        "another release of econ-review finalized this review, and it stays valid as it was delivered "
        f"(--check). Finalizing it again with {skill_version.SKILL_VERSION} applies every rule of "
        f"{skill_version.SKILL_VERSION}"
    )


def finalize(review_dir: Path, *, renderer: str = "auto", all_errors: bool = False) -> None:
    review_dir = review_dir.expanduser().absolute()
    reject_symlinks(review_dir)
    review_dir = review_dir.resolve(strict=True)
    if errors := completion_preflight(review_dir, renderer=renderer, finalizing=True):
        errors = errors if all_errors else group_errors(errors)
        raise ValueError("completion preflight failed:\n- " + "\n- ".join(errors))
    with tempfile.TemporaryDirectory(prefix="econ-review-finalize-") as temporary:
        staged = Path(temporary) / "review"
        shutil.copytree(review_dir, staged, copy_function=copy_or_link)
        staged_run = load_object(staged / "run.json")
        mark_complete(staged_run, load_object(staged / "findings.json"))
        atomic_write_json(staged, "run.json", staged_run)
        finalization_path = staged / "finalization.json"
        if finalization_path.exists():
            finalization_path.unlink()
        run_generators(staged, check=False, renderer=renderer)
        run_generators(staged, check=True, renderer=renderer)
        staged_run = synchronize_renderer_provenance(staged)
        timing_completed = finish_delivery_for_finalizer(staged)
        if timing_completed:
            staged_run = load_object(staged / "run.json")
        atomic_write_json(staged, "finalization.json", receipt(staged, staged_run))
        errors = validate_review(staged)
        if errors:
            raise ValueError("staged package failed validation:\n- " + "\n- ".join(errors))

        # The receipt is the commit marker and is deliberately written last.
        text_commit_paths = [
            "run.json", "review-manifest.json", "README.md", "report.md", "fix-plan.md",
            "evidence/verification.md", "evidence/sources.md",
        ]
        if staged_run.get("mode") == "full":
            text_commit_paths.append("evidence/coverage.md")
        if staged_run.get("prior_round") is not None:
            text_commit_paths.append("evidence/round-reconciliation.md")
        if (staged / "editing-comments.md").exists():
            text_commit_paths.append("editing-comments.md")
        profile_relative = "evidence/pdf-render-profile.json"
        binary_commit_paths = ["paper-review.pdf"]
        if (staged / profile_relative).exists():
            binary_commit_paths.append(profile_relative)
        # A quick review loses its editing report with its last editing comment.
        dropped_paths = [
            relative for relative in (profile_relative, "editing-comments.md") if not (staged / relative).exists()
        ]
        rollback_paths = list(dict.fromkeys(
            text_commit_paths
            + binary_commit_paths
            + dropped_paths
            + [profile_relative, "finalization.json", TIMING_STATE_NAME]
        ))
        previous = {
            relative: safe_read_bytes(review_dir, relative)
            for relative in rollback_paths
            if (review_dir / relative).exists()
        }
        try:
            for relative in text_commit_paths:
                atomic_write_text(review_dir, relative, (staged / relative).read_text(encoding="utf-8"))
            for relative in binary_commit_paths:
                atomic_write_bytes(review_dir, relative, safe_read_bytes(staged, relative))
            for relative in dropped_paths:
                stale = review_dir / relative
                if stale.exists() and not stale.is_symlink():
                    stale.unlink()
            timing_state = review_dir / TIMING_STATE_NAME
            if timing_completed and timing_state.exists():
                timing_state.unlink()
            atomic_write_json(review_dir, "finalization.json", load_object(staged / "finalization.json"))
            # The staged package already passed a full independent generator
            # replay. After committing those exact bytes, revalidate hashes,
            # source bindings, semantics, and receipt closure without compiling
            # the PDF a third time.
            errors = validate_review(review_dir)
            if errors:
                raise ValueError("committed package failed final check:\n- " + "\n- ".join(errors))
        except Exception as exc:
            try:
                for relative in rollback_paths:
                    if relative in previous:
                        atomic_write_bytes(review_dir, relative, previous[relative])
                    else:
                        path = review_dir / relative
                        if path.exists() and not path.is_symlink():
                            path.unlink()
            except Exception as rollback_exc:
                raise ValueError(f"{exc}; rollback failed: {rollback_exc}") from rollback_exc
            raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review_dir", type=Path)
    parser.add_argument("--check", action="store_true", help="Check an existing finalized package without writing")
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="Show everything that would stop finalization, without changing the package",
    )
    parser.add_argument(
        "--all-errors",
        action="store_true",
        help="List each problem, also when many differ only in the ID they name",
    )
    parser.add_argument(
        "--renderer",
        choices=REPORT_RENDERERS,
        default="auto",
        help=(
            "Report backend for finalization (default: health-checked TeX, then ReportLab); "
            "use reportlab for an explicit portable override"
        ),
    )
    parser.add_argument(
        "--delivery-dir",
        type=Path,
        help=(
            "Create a clean reader delivery directory after finalization. "
            "When review_dir is named supporting, its parent is used automatically."
        ),
    )
    args = parser.parse_args()
    review_dir = args.review_dir.expanduser().absolute()
    delivery_dir = args.delivery_dir
    if delivery_dir is None and review_dir.name == "supporting":
        delivery_dir = review_dir.parent
    try:
        if args.check and args.preflight:
            raise ValueError("--check and --preflight are mutually exclusive")
        if args.check:
            if args.delivery_dir is not None:
                raise ValueError("--delivery-dir cannot be combined with --check")
            errors = check(review_dir, renderer=args.renderer)
            if errors:
                raise ValueError("\n- ".join(errors))
        elif args.preflight:
            notes: list[str] = []
            errors = completion_preflight(review_dir, renderer=args.renderer, notes=notes)
            if delivery_dir is not None and review_dir.is_dir():
                from create_delivery import check_delivery_destination

                try:
                    check_delivery_destination(review_dir, delivery_dir)
                except (OSError, ValueError) as exc:
                    errors.append(str(exc))
            for note in filter(None, (
                earlier_release_note(review_dir), *notes, *wording_notes(review_dir),
            )):
                print(f"note: {note}", flush=True)
            if errors:
                raise ValueError("\n- ".join(errors if args.all_errors else group_errors(errors)))
        else:
            if note := earlier_release_note(review_dir):
                print(f"note: {note}", flush=True)
            if delivery_dir is not None:
                from create_delivery import check_delivery_destination, create_delivery

                check_delivery_destination(args.review_dir, delivery_dir)
            finalize(args.review_dir, renderer=args.renderer, all_errors=args.all_errors)
            if delivery_dir is not None:
                create_delivery(
                    args.review_dir,
                    delivery_dir,
                    replace=True,
                    prevalidated=True,
                )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(1, f"finalization failed: {exc}\n")
    action = "completion preflight" if args.preflight else "finalization"
    print(f"econ-review {action} passed: {args.review_dir}")
    return 0


if __name__ == "__main__":
    from cli_io import configure_utf8_stdio

    configure_utf8_stdio()
    raise SystemExit(main())
