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
from east_asian import one_line, word_count  # noqa: E402
from safe_io import atomic_write_text, strict_json_load  # noqa: E402
from generate_reports import (  # noqa: E402
    comment_location,
    merge_sentences,
    names_location,
    order_of_work,
    reader_facing_locator,
    restates,
    split_sentences,
    with_sections,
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
) -> list[dict[str, Any]]:
    """Drop prerequisites that an earlier revision already closed."""
    resolved = {
        row.get("id") for row in ledger["findings"]
        if isinstance(row, dict) and row.get("status") == "resolved"
    }
    kept: list[dict[str, Any]] = []
    for row in rows:
        fix = row.get("fix")
        dependencies = fix.get("dependencies") if isinstance(fix, dict) else None
        if isinstance(dependencies, list) and resolved.intersection(dependencies):
            row = {**row, "fix": {
                **fix, "dependencies": [item for item in dependencies if item not in resolved],
            }}
        kept.append(row)
    return kept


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
        flags=re.IGNORECASE | re.ASCII,
    )


def combined_action(fix: dict[str, Any], finding_id: str, minimum_repair: Any = None) -> str:
    """Give the minimum repair.

    The comment's Suggestions print the minimum repair and then every step of
    ``fix.how`` that adds something. The introduction of the plan says so, and
    the plan does not print those steps again. ``fix.what`` stands in for the
    minimum repair in older ledgers.
    """
    what = split_sentences(str(minimum_repair or fix.get("what") or ""))
    how = split_sentences(str(fix.get("how") or ""))
    first = what or how
    if not first:
        raise ValueError(f"{finding_id} fix.what or fix.how must state an author action")
    # A step that says all of the minimum repair, and more, takes its place.
    return " ".join(
        step for step in merge_sentences(what + how)
        if step in first or any(restates(sentence, step) for sentence in first)
    )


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


def narrows_the_claim(row: dict[str, Any]) -> bool:
    """Say whether the repair itself is to narrow the claim."""
    return row.get("repairability") == "claim_narrowing" or row["fix"].get("strategy") == "narrow_claim"


def narrower_claim(row: dict[str, Any], action: str) -> str:
    """Give the narrower claim where it is the repair, unless the item has it already.

    Beside another repair, the sentence would describe results that this repair
    or another comment may still change, so it stays in findings.json. Beside a
    replacement, it would be a second text for the same claim.
    """
    def plain(text: str) -> str:
        return " ".join(re.findall(r"\w+", text.casefold()))

    claim = " ".join(str(row["fix"].get("claim_narrowing_alternative") or "").split())
    if not narrows_the_claim(row) or row["fix"].get("patch") or plain(claim) in plain(action):
        return ""
    return claim


def feasibility_text(row: dict[str, Any]) -> str:
    """Say what the full repair needs, if the present design cannot support it."""
    fix = row["fix"]
    if fix.get("current_design_can_support_primary_fix") is True:
        return ""
    narrows = narrows_the_claim(row)  # The action has said so already.
    if fix.get("requires_new_data") is True:
        return "The full repair needs new data." + ("" if narrows else " Without them, narrow the claim.")
    return "The present design cannot support the full repair." + (
        "" if narrows else " Change the design or narrow the claim."
    )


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
    before, after = (one_line(str(patch.get(name) or "")) for name in ("before", "after"))
    if not before or not after:
        return ""
    # A short replacement such as "the" also occurs in actions that do not give it.
    given = (
        rf"[“\"]{re.escape(after)}[”\"]"
        rf"|(?<!\w){re.escape(before)}[”\"]? (?:to|with|by|for) [“\"]?{re.escape(after)}(?!\w|\.\d)"
    )
    if re.search(given, action) or (word_count(after) > 3 and after in action):
        return ""
    return f"“{before}” with “{after}”"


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
    ledger = with_sections(review_dir, load(review_dir / "findings.json"))
    rows = without_resolved_dependencies(active_findings(ledger), ledger)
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
    labels_by_id = comment_labels(rows)
    listed_copyedits = inventoried_copyedits(review_dir)
    actions: dict[str, str] = {}
    replacements: dict[str, str] = {}
    narrower_claims: dict[str, str] = {}
    for row in rows:
        finding_id, fix = str(row.get("id")), row.get("fix", {})
        actions[finding_id] = without_self_reference(
            combined_action(fix, finding_id, row.get("minimum_repair")), finding_id,
        )
        if finding_id not in listed_copyedits:
            replacements[finding_id] = replacement_text(fix, actions[finding_id])
        narrower_claims[finding_id] = narrower_claim(row, actions[finding_id])

    target = run.get("target") if isinstance(run.get("target"), dict) else {}
    venue = target_label(target)
    levels = [key for key in ("P0", "P1", "P2") if any(bucket(row) == key for row in rows)]
    synthesis_path = review_dir / "synthesis.json"
    first = order_of_work(ledger, load(synthesis_path) if synthesis_path.is_file() else {})
    # The order is by importance, so wording may come before work that changes it.
    exception = (
        f", but leave changes that only reword a number or a claim until you have settled {first}, "
        "because that work can change the results" if first else ""
    )
    intro = [
        f"Work through {', then '.join(levels)}, in the order listed{exception}.",
        "Within a priority level, prerequisites come first and the rest follow the report's order of importance.",
    ] if len(levels) > 1 else [
        f"Work through the items in the order listed{exception}.",
        "Prerequisites come first and the rest follow the report's order of importance.",
    ]
    intro = [
        *(intro if len(rows) > 1 else []),
        "A later review confirms whether each revision resolves the concern by comparing it with the "
        "**Done when** condition.",
    ]
    reading = [
        "Items keep the numbers they have in the referee report (**Comment N**) and the editing comments "
        "(**Editing comment N**), so each number names the same issue in every document."
        if any(report_channel(row) == "writing" for row in rows)
        else "Items keep the numbers they have in the referee report (**Comment N**), so each number names "
        "the same issue in both documents.",
        "The plan gives the main repair and the test for when it is done; the comment gives the evidence, "
        "the reasons, and every step.",
    ]
    if any(feasibility_text(row) for row in rows):
        reading.append("Unless an item says otherwise, the present design can support the repair.")
    if any(replacements.values()):
        reading.append("A **Replace** line gives wording for the present text.")
    if any(narrower_claims.values()):
        reading.append("A **Narrower claim** line says what the paper could claim instead.")
    if any(replacements.values()) or any(narrower_claims.values()):
        reading.append("Use such wording only if it is still right once the repairs are done.")
    lines = [
        "# Revision Plan",
        "",
        review_navigation(review_dir),
        "",
        f"Objective: improve the paper for {venue} by resolving the verified concerns below.",
        "",
        "## How to use this plan",
        "",
        " ".join(intro),
        "",
        " ".join(reading),
        "",
    ]
    labels = {
        "P0": "P0 — essential before submission",
        "P1": "P1 — substantive revision",
        "P2": "P2 — copyediting and optional polish",
    }
    ordered = dependency_order(rows)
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
            finding_id = str(row.get("id"))
            fields = [
                ("Severity", row.get("severity")),
                ("Where", where_text(row)),
                ("Action", actions[finding_id]),
                ("Replace", replacements.get(finding_id)),
                ("Narrower claim", narrower_claims[finding_id]),
                ("Payoff", without_self_reference(fix.get("publishability"), finding_id)),
                ("Done when", without_self_reference(fix.get("resolved_when"), finding_id)),
                ("Feasibility", feasibility_text(row)),
                ("Effort", str(fix.get("effort") or "").replace("-", " ")),
                ("Dependencies", ", ".join(labels_by_id[str(item)] for item in fix.get("dependencies") or [])),
            ]
            lines.extend([
                f"### {labels_by_id[finding_id]}: {row.get('title') or row.get('issue')}",
                f"<!-- finding_id: {finding_id} -->",
                "",
                *(f"- {'[ ] ' if name == 'Action' else ''}**{name}:** {value}" for name, value in fields if value),
                "",
            ])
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
