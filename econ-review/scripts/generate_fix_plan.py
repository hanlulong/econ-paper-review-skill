#!/usr/bin/env python3
"""Generate a dependency-aware P0/P1/P2 revision plan from findings.json."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_io import atomic_write_text, strict_json_load  # noqa: E402
from generate_reports import (  # noqa: E402
    comment_location,
    names_location,
    quick_major_rows,
    reader_facing_locator,
    restates,
    split_sentences,
)


NAVIGATION_START = "<!-- review-navigation:start -->"
NAVIGATION_END = "<!-- review-navigation:end -->"

SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}
DECISION_ROLE_ORDER = {
    "potentially_dispositive": 0,
    "posture_material": 1,
    "revision_value": 2,
    "polish": 3,
}


def reviewer_order_key(row: dict[str, Any]) -> tuple[int, int, int, str]:
    return (
        SEVERITY_ORDER.get(str(row.get("severity")), 99),
        DECISION_ROLE_ORDER.get(str(row.get("decision_role")), 99),
        row.get("importance_rank", 10**9),
        str(row.get("id") or ""),
    )


def load(path: Path) -> dict[str, Any]:
    value = strict_json_load(path)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def active_findings(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    rows = ledger.get("findings")
    if not isinstance(rows, list):
        raise ValueError("findings.json must contain a findings array")
    return [
        row for row in rows
        if isinstance(row, dict)
        and row.get("status") not in {"dismissed", "resolved"}
        and row.get("severity") in {"critical", "major", "minor", "info"}
    ]


def without_resolved_dependencies(
    rows: list[dict[str, Any]], ledger: dict[str, Any],
) -> tuple[list[dict[str, Any]], set[str]]:
    """Drop prerequisites that an earlier revision already closed.

    Also return the IDs of the findings that lost one, so the plan can say that
    nothing remains to be done first.
    """
    resolved = {
        row.get("id") for row in ledger["findings"]
        if isinstance(row, dict) and row.get("status") == "resolved"
    }
    kept: list[dict[str, Any]] = []
    affected: set[str] = set()
    for row in rows:
        fix = row.get("fix")
        dependencies = fix.get("dependencies") if isinstance(fix, dict) else None
        if isinstance(dependencies, list) and resolved.intersection(dependencies):
            affected.add(str(row.get("id")))
            row = {**row, "fix": {
                **fix, "dependencies": [item for item in dependencies if item not in resolved],
            }}
        kept.append(row)
    return kept, affected


def dependency_order(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {row.get("id"): row for row in rows}
    if len(by_id) != len(rows) or None in by_id:
        raise ValueError("active findings must have unique nonempty IDs")
    for row in rows:
        finding_id = row.get("id")
        dependencies = row.get("fix", {}).get("dependencies", [])
        unknown = sorted(set(dependencies) - set(by_id))
        if unknown:
            raise ValueError(f"{finding_id} has unknown or inactive dependencies: {', '.join(unknown)}")
        if finding_id in dependencies:
            raise ValueError(f"{finding_id} cannot depend on itself")
        for dependency in dependencies:
            if SEVERITY_ORDER.get(str(by_id[dependency].get("severity")), 99) > SEVERITY_ORDER.get(str(row.get("severity")), 99):
                raise ValueError(
                    f"{finding_id} depends on lower-severity {dependency}; merge the shared root cause "
                    "or align the severities so the revision plan remains severity-first"
                )
    # Emit one item at a time: the most important item whose prerequisites are
    # already listed. Prerequisites still come first, but an unrelated minor
    # item no longer jumps ahead of a major one just because it has no
    # dependencies.
    pending = set(by_id)
    emitted: list[dict[str, Any]] = []
    while pending:
        ready = [
            by_id[finding_id] for finding_id in pending
            if not {
                dependency for dependency in by_id[finding_id].get("fix", {}).get("dependencies", [])
                if dependency in by_id
            } & pending
        ]
        if not ready:  # Preserve deterministic output while exposing a dependency cycle.
            cycle = ", ".join(sorted(pending))
            raise ValueError(f"finding dependency cycle: {cycle}")
        row = min(ready, key=reviewer_order_key)
        emitted.append(row)
        pending.remove(row.get("id"))
    return emitted


def report_channel(row: dict[str, Any]) -> str:
    return "writing" if row.get("report_channel", "substance") == "writing" else "substance"


def comment_labels(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Return the label each finding carries in the author-facing reports.

    The referee report numbers substance comments ``Comment 1..N`` and the
    editing document numbers its comments ``Editing comment 1..M``, each in
    importance order. The plan reuses those labels so that "Comment 8" means
    the same issue in every document.
    """
    labels: dict[str, str] = {}
    for channel, prefix in (("substance", "Comment"), ("writing", "Editing comment")):
        selected = sorted((row for row in rows if report_channel(row) == channel), key=reviewer_order_key)
        for index, row in enumerate(selected, start=1):
            labels[str(row.get("id"))] = f"{prefix} {index}"
    return labels


TIER_LABELS = {
    "top-general": "a top general-interest journal",
    "leading-field": "a leading field journal",
    "standard-field": "a field journal",
    "regional-specialized": "a regional or specialized journal",
}


def target_label(target: dict[str, Any]) -> str:
    """Name the target audience in prose, never as a raw schema value."""
    venue = str(target.get("venue") or "").strip()
    if venue:
        return venue
    return TIER_LABELS.get(str(target.get("tier") or ""), "the intended audience")


def bucket(row: dict[str, Any]) -> str:
    role = row.get("decision_role")
    if row.get("severity") == "critical":
        return "P0"
    if role == "potentially_dispositive":
        return "P0"
    if role == "posture_material":
        return "P1"
    if role == "revision_value":
        return "P1"
    if role == "polish":
        return "P2"
    if row.get("essential"):
        return "P0"
    if row.get("severity") in {"critical", "major"}:
        return "P1"
    return "P2"


def without_self_reference(value: Any, finding_id: str) -> str:
    """Keep a finding ID unique to its plan heading.

    Findings may carry their own ID in author-facing repair prose. Repeating it
    in the generated action, payoff, or completion text makes machine linking
    ambiguous and causes the plan to read like a database export. Dependency
    IDs remain untouched because they refer to different findings.
    """
    return re.sub(
        rf"\b{re.escape(finding_id)}\b",
        "this finding",
        str(value or ""),
        flags=re.IGNORECASE,
    )


def combined_action(fix: dict[str, Any], finding_id: str, minimum_repair: Any = None) -> str:
    """Keep the minimum repair and the full implementation steps.

    The plan is what an author or agent acts on, so ``fix.how`` is kept in
    full unless one field restates all of the other. Its steps refer to the
    minimum repair, as "the first option" does, so that repair comes first.
    ``fix.what`` stands in for it in older ledgers.
    """
    what = re.sub(r"\s+", " ", str(minimum_repair or fix.get("what") or "")).strip()
    how = re.sub(r"\s+", " ", str(fix.get("how") or "")).strip()
    if not what and not how:
        raise ValueError(f"{finding_id} fix.what or fix.how must state an author action")

    if not what or not how:
        return what or how

    def covered(text: str, by: str) -> bool:
        return all(
            any(restates(sentence, other) for other in split_sentences(by))
            for sentence in split_sentences(text)
        )

    if covered(how, what):
        return what
    return how if covered(what, how) else f"{what} {how}"


def reject_generic_plan_text(row: dict[str, Any]) -> None:
    """Fail closed when canonical plan fields still contain migration boilerplate."""
    finding_id = str(row.get("id") or "unknown finding")
    fix = row.get("fix")
    if not isinstance(fix, dict):
        raise ValueError(f"{finding_id} must contain a structured fix object")
    publishability = str(fix.get("publishability") or "").strip()
    resolved_when = str(fix.get("resolved_when") or "").strip()
    if re.match(r"^Closing .+ removes the submission risk", publishability, re.IGNORECASE):
        raise ValueError(
            f"{finding_id} fix.publishability uses migration boilerplate; "
            "replace it with the paper-specific benefit of resolving the issue"
        )
    if re.match(rf"^{re.escape(finding_id)} closes when\b", resolved_when, re.IGNORECASE):
        raise ValueError(
            f"{finding_id} fix.resolved_when uses migration boilerplate; "
            "replace it with observable completion evidence"
        )
    if re.match(
        r"^(?:The revised paper|The paper) (?:visibly )?implements (?:this|the) (?:repair|correction)\b",
        resolved_when,
        re.IGNORECASE,
    ):
        raise ValueError(
            f"{finding_id} fix.resolved_when uses generic completion boilerplate; "
            "name the observable paper-specific state that closes the finding"
        )


def sharing_ids(rows: list[dict[str, Any]], texts: list[str], repeated: list[str]) -> str:
    """Name the findings that share each repeated sentence."""
    return "; ".join(
        " and ".join(str(row.get("id")) for row, value in zip(rows, texts) if value == text)
        for text in repeated
    )


def review_navigation(review_dir: Path) -> str:
    """Return compact links among the author-facing review artifacts."""
    links = [
        "[Start here](README.md)",
        "[Referee report](report.md)",
    ]
    if (review_dir / "editing-comments.md").exists():
        links.append("[Editing comments](editing-comments.md)")
    links.append("[Revision plan](fix-plan.md)")
    return "\n".join([
        NAVIGATION_START,
        "> **Review files:** " + " · ".join(links),
        NAVIGATION_END,
    ])


def feasibility_text(fix: dict[str, Any]) -> str:
    """Explain feasibility in author language without manufacturing a task."""
    if fix.get("current_design_can_support_primary_fix") is True:
        return "The current design can support this repair."
    if fix.get("requires_new_data") is True:
        alternative = str(fix.get("claim_narrowing_alternative") or "").strip()
        if alternative:
            return "The primary repair needs new evidence. A current-paper alternative is: " + alternative
        return "The primary repair needs new evidence; otherwise narrow the affected claim."
    alternative = str(fix.get("claim_narrowing_alternative") or "").strip()
    if alternative:
        return "The primary repair is not supported by the current design. A bounded alternative is: " + alternative
    return "The primary repair is not supported by the current design; redesign or narrow the affected claim."


def where_text(row: dict[str, Any]) -> str:
    """List every place the repair touches, leaving out a label an author cannot use."""
    places: list[str] = []
    for value in row.get("related_locations") or []:
        try:
            place = reader_facing_locator(value, "related location")
        except ValueError:
            continue
        if place not in places:
            places.append(place)
    try:
        here = comment_location(row)
    except ValueError:
        here = []
    # The inventory of locations normally includes the one in the comment.
    if here and here != ["Manuscript"] and not any(names_location(place, here[0]) for place in places):
        places.insert(0, ", ".join(here))
    return "; ".join(places)


def replacement_text(fix: dict[str, Any], action: str) -> str:
    """Give the exact new wording, unless the action already quotes it."""
    patch = fix.get("patch")
    if not isinstance(patch, dict):
        return ""
    before, after = (" ".join(str(patch.get(name) or "").split()) for name in ("before", "after"))
    if not before or not after:
        return ""
    # A short replacement such as "the" also occurs in actions that do not give it.
    given = (
        rf"[“\"]{re.escape(after)}[”\"]"
        rf"|(?<!\w){re.escape(before)}[”\"]? (?:to|with|by|for) [“\"]?{re.escape(after)}(?!\w|\.\d)"
    )
    if re.search(given, action) or (len(after.split()) > 3 and after in action):
        return ""
    return f"“{before}” with “{after}”"


def claim_text(row: dict[str, Any]) -> str:
    """Say when the repair narrows a claim, and what the narrower claim could be."""
    fix = row.get("fix") or {}
    alternative = " ".join(str(fix.get("claim_narrowing_alternative") or "").split())
    if row.get("repairability") == "claim_narrowing":
        lead = "This repair narrows the claim"
    elif alternative:
        lead = "Without this repair, the claim has to be narrowed"
    else:
        return ""
    return f"{lead}, for example: {alternative}" if alternative else f"{lead}."


def inventoried_copyedits(review_dir: Path) -> set[str]:
    """Findings whose exact replacement the editing comments already list."""
    path = review_dir / "evidence" / "writing.json"
    rows = load(path).get("mechanics") if path.is_file() else None
    return {
        finding_id
        for row in rows or [] if isinstance(row, dict) and row.get("occurrences")
        for finding_id in row.get("finding_ids") or []
    }


def render(review_dir: Path) -> str:
    run = load(review_dir / "run.json")
    ledger = load(review_dir / "findings.json")
    rows, resolved_prerequisites = without_resolved_dependencies(active_findings(ledger), ledger)
    for row in rows:
        if row.get("severity") == "critical" and not (
            row.get("decision_role") == "potentially_dispositive"
            and row.get("essential") is True
        ):
            raise ValueError(
                f"{row.get('id')} is critical and must be potentially_dispositive, "
                "essential, and P0 before submission"
            )
        reject_generic_plan_text(row)
    closures = [
        re.sub(r"\s+", " ", str(row.get("fix", {}).get("resolved_when", ""))).strip().lower()
        for row in rows
    ]
    repeated = [text for text, count in Counter(closures).items() if text and count > 1]
    if repeated:
        raise ValueError(
            "resolved_when text must be paper-specific; duplicate closure detected in "
            + sharing_ids(rows, closures, repeated)
        )
    payoffs = [
        re.sub(r"\s+", " ", str(row.get("fix", {}).get("publishability", ""))).strip().lower()
        for row in rows
    ]
    repeated_payoffs = [text for text, count in Counter(payoffs).items() if text and count > 1]
    if repeated_payoffs:
        raise ValueError(
            "publishability text must be finding-specific; duplicate payoff detected in "
            + sharing_ids(rows, payoffs, repeated_payoffs)
        )

    if not rows:
        return "\n".join([
            "# Revision Plan", "", review_navigation(review_dir), "",
            "There are no open comments, so no revision is outstanding.",
        ]) + "\n"
    listed_copyedits = inventoried_copyedits(review_dir)
    actions: dict[str, str] = {}
    replacements: dict[str, str] = {}
    for row in rows:
        finding_id, fix = str(row.get("id")), row.get("fix", {})
        actions[finding_id] = without_self_reference(
            combined_action(fix, finding_id, row.get("minimum_repair")), finding_id,
        )
        if finding_id not in listed_copyedits:
            replacements[finding_id] = replacement_text(fix, actions[finding_id])

    target = run.get("target") if isinstance(run.get("target"), dict) else {}
    venue = target_label(target)
    lines = [
        "# Revision Plan",
        "",
        review_navigation(review_dir),
        "",
        f"Objective: improve the paper for {venue} by resolving the verified concerns below.",
        "",
        "## How to use this plan",
        "",
        "Work from P0 to P2. A later review confirms whether each revision resolves the concern by comparing it with the **Done when** condition.",
        "",
        (
            "Items keep the numbers they have in the referee report (**Comment N**) and the editing comments "
            "(**Editing comment N**), so each number names the same issue in every document."
            if any(report_channel(row) == "writing" for row in rows)
            else "Items keep the numbers they have in the referee report (**Comment N**), so each number names "
            "the same issue in both documents."
        )
        + " The comment gives the evidence and the reasons; the plan gives the steps."
        + " Within a priority level, prerequisites come first and the rest follow the report's order of importance.",
        "",
        "Unless an item says otherwise, the current design can support the stated repair. Items that need new evidence or claim narrowing say so explicitly."
        + (
            " A **Replace** line gives wording for the present text; use it only if it is still right once the action is done."
            if any(replacements.values()) else ""
        ),
        "",
    ]
    labels = {
        "P0": "P0 — essential before submission",
        "P1": "P1 — substantive revision",
        "P2": "P2 — copyediting and optional polish",
    }
    ordered = dependency_order(rows)
    display_order = [
        row
        for priority in ("P0", "P1", "P2")
        for row in ordered
        if bucket(row) == priority
    ]
    labels_by_id = comment_labels(display_order)
    if quick := quick_major_rows(ledger):
        lines.extend([
            "This major point is quick to fix and depends on nothing else, so it can be corrected first:"
            if len(quick) == 1
            else "These major points are quick to fix and depend on nothing else, so they can be corrected first:",
            "",
            *(
                f"- {labels_by_id[str(row.get('id'))]}: {row.get('title') or row.get('issue')}"
                for row in quick
            ),
            "",
        ])
    bucket_priority = {"P0": 0, "P1": 1, "P2": 2}
    by_id = {row.get("id"): row for row in rows}
    for row in rows:
        for dependency in row.get("fix", {}).get("dependencies", []):
            if bucket_priority[bucket(by_id[dependency])] > bucket_priority[bucket(row)]:
                raise ValueError(
                    f"{row.get('id')} depends on lower-priority {dependency}; promote the prerequisite or revise the dependency"
                )
    for key in ("P0", "P1", "P2"):
        selected = [row for row in ordered if bucket(row) == key]
        if not selected:
            continue
        lines.extend([f"## {labels[key]}", ""])
        for row in selected:
            fix = row.get("fix", {})
            dependencies = fix.get("dependencies") or []
            finding_id = str(row.get("id"))
            where = where_text(row)
            replacement = replacements.get(finding_id)
            supported = fix.get("current_design_can_support_primary_fix") is True
            claim = claim_text(row) if supported else ""  # Otherwise Feasibility says it.
            payoff = without_self_reference(fix.get("publishability"), finding_id)
            closure = without_self_reference(fix.get("resolved_when"), finding_id)
            item_lines = [
                f"### {labels_by_id[finding_id]}: {row.get('title') or row.get('issue')}",
                f"<!-- finding_id: {finding_id} -->",
                "",
                f"- **Severity:** {row.get('severity')}",
                *([f"- **Where:** {where}"] if where else []),
                f"- [ ] **Action:** {actions[finding_id]}",
                *([f"- **Replace:** {replacement}"] if replacement else []),
                *([f"- **Claim:** {claim}"] if claim else []),
                f"- **Payoff:** {payoff}",
                f"- **Done when:** {closure}",
            ]
            if not supported:
                item_lines.append(f"- **Feasibility:** {feasibility_text(fix)}")
            item_lines.extend([
                f"- **Effort:** {fix.get('effort')}",
                "- **Dependencies:** "
                + (
                    "; ".join(
                        f"{labels_by_id[str(dependency)]}: "
                        f"{by_id[dependency].get('title') or by_id[dependency].get('issue')}"
                        for dependency in dependencies
                    )
                    if dependencies
                    else "None remaining"
                    if finding_id in resolved_prerequisites
                    else "None"
                ),
                "",
            ])
            lines.extend(item_lines)
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review_dir", type=Path)
    parser.add_argument("--check", action="store_true", help="Fail if the existing fix-plan.md differs")
    args = parser.parse_args()
    try:
        output = render(args.review_dir)
        destination = args.review_dir / "fix-plan.md"
        if args.check:
            if not destination.exists() or destination.read_text(encoding="utf-8") != output:
                raise ValueError(f"{destination} is not synchronized with findings.json")
        else:
            atomic_write_text(args.review_dir, "fix-plan.md", output)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(1, f"fix-plan generation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    from cli_io import configure_utf8_stdio

    configure_utf8_stdio()
    raise SystemExit(main())
