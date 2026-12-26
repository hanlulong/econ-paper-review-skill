#!/usr/bin/env python3
"""Generate the v0.3+ referee presentation from canonical JSON state."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from east_asian import join_lines, one_line, place_in_english, whole_phrase, with_full_stop  # noqa: E402
from round_reconciliation import (  # noqa: E402
    printed_literature,
    printed_writing_audit,
    rejection_grounds,
    set_aside_comments,
)
from safe_io import atomic_write_text, canonical_portable_path, strict_json_load  # noqa: E402
from query_source import SourceQuery  # noqa: E402
from source_text import drop_pdf_markers  # noqa: E402


POSTURE = {
    "reject": "Reject",
    "weak_r_and_r": "Weak R&R",
    "strong_r_and_r": "Strong R&R",
    "accept": "Accept",
    "not_assessed": "Not assessed",
}

SEVERITY_ORDER = {
    "critical": 0,
    "major": 1,
    "minor": 2,
    "info": 3,
}

DECISION_ROLE_ORDER = {
    "potentially_dispositive": 0,
    "posture_material": 1,
    "revision_value": 2,
    "polish": 3,
}

NAVIGATION_START = "<!-- review-navigation:start -->"
NAVIGATION_END = "<!-- review-navigation:end -->"
ASSESSMENT_BOUNDARY_HEADING = re.compile(
    r"^#{1,6}[ \t]+Assessment[ \t-]+Boundar(?:y|ies)\b.*$",
    re.MULTILINE | re.IGNORECASE,
)
JOURNAL_FIT_HEADING = re.compile(
    r"^#{1,6}[ \t]+Journal[ \t-]+fit\b.*$",
    re.MULTILINE | re.IGNORECASE,
)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
PDF_PAGE_LOCATOR = re.compile(
    r"\b(?:PDF\s+)?p(?:age)?\.?\s*(?:=\s*)?([0-9]+)\b|\bpage\s*=\s*([0-9]+)\b",
    re.IGNORECASE,
)
# Canonical source locators deliberately retain exact ingestion provenance.
# These tokens are useful to validators and later review rounds, but are not
# meaningful author-facing locations. ASCII matching finds a token that touches
# a Chinese letter, as in "见SRC-01".
# "Household block: equations" and "block = 4 quarters" are ordinary economics, so
# a bare "block:" counts only before a value that looks like an ingestion ID. In
# "exogenous block: AR1 processes", AR1 does not.
_BLOCK_ID_VALUE = r"(?-i:[A-Z]{2,}[A-Z0-9-]*[0-9]{3})"
AUDIT_LOCATOR_TOKEN = re.compile(
    r"(?:"
    r"\b(?:SRC-[0-9]{2,}(?:-PDF-B[0-9]{4,})?|ANC-[0-9]{2,}|PDF-B[0-9]{4,})\b"
    r"|\bbbox\b"
    rf"|\bblock\s*[:=]\s*(?:{_BLOCK_ID_VALUE}|[0-9]+\b)"
    r"|\b(?:block_id|anchor_id|source_id)\s*[:=]\s*\S+"
    r"|\bblock\s+id\s*[:=]\s*\S+"
    r"|\bblock\s+(?:SRC-[0-9]{2,}-PDF-B[0-9]{4,}|PDF-B[0-9]{4,})\b"
    r"|\b(?:extraction_method|parser_method|ocr_method)\s*[:=]\s*\S+"
    r"|\bmethod\s*[:=]\s*(?:pdf_text_layer|ocr|tesseract|poppler|mathpix)\b"
    r"|\bsha(?:-?256)?\s*[:=]\s*[0-9a-f]{32,64}\b"
    r"|\bpage\s*=\s*[0-9]+\b"
    r"|<!--|-->"
    r")",
    re.IGNORECASE | re.ASCII,
)
VISIBLE_AUDIT_PROVENANCE = re.compile(
    r"(?:"
    r"\b(?:SRC-[0-9]{2,}(?:-PDF-B[0-9]{4,})?|ANC-[0-9]{2,}|PDF-B[0-9]{4,})\b"
    r"|\bbbox\s*(?:[:=]\s*|\s+)[-+]?(?:[0-9]|\.[0-9])"
    rf"|\bblock\s*[:=]\s*{_BLOCK_ID_VALUE}"
    r"|\b(?:block_id|anchor_id|source_id)\s*[:=]\s*\S+"
    r"|\bblock\s+id\s*[:=]\s*\S+"
    r"|\b(?:extraction_method|parser_method|ocr_method)\s*[:=]\s*\S+"
    r"|\bmethod\s*[:=]\s*(?:pdf_text_layer|ocr|tesseract|poppler|mathpix)\b"
    r"|\bsha(?:-?256)?\s*[:=]\s*[0-9a-f]{32,64}\b"
    # The ingestion marker reads "...; page=3; bbox=...".
    r"|;\s*page\s*=\s*[0-9]+\b|\bpage\s*=\s*[0-9]+\s*;"
    r")",
    re.IGNORECASE | re.ASCII,
)


def review_navigation(include_writing: bool) -> str:
    links = [
        "[Start here](README.md)",
        "[Referee report](report.md)",
    ]
    if include_writing:
        links.append("[Editing comments](editing-comments.md)")
    links.append("[Revision plan](fix-plan.md)")
    return "\n".join([
        NAVIGATION_START,
        "> **Review files:** " + " · ".join(links),
        NAVIGATION_END,
    ])


def without_navigation(markdown: str) -> str:
    """Remove an earlier generated navigation block before regenerating it."""
    pattern = re.compile(
        rf"\n?{re.escape(NAVIGATION_START)}.*?{re.escape(NAVIGATION_END)}\n?",
        re.DOTALL,
    )
    return pattern.sub("\n\n", markdown, count=1).strip()


def add_navigation(markdown: str, include_writing: bool) -> str:
    """Place navigation directly below the document title."""
    clean = without_navigation(markdown)
    title, separator, body = clean.partition("\n")
    if not separator:
        raise ValueError("author-facing Markdown must contain a title and body")
    return f"{title}\n\n{review_navigation(include_writing)}\n\n{body.lstrip()}"


def markdown_anchor(index: int, title: str) -> str:
    slug = "".join(character.lower() for character in title if character.isalnum() or character in " -_")
    slug = re.sub(r"[\s_]+", "-", slug).strip("-")
    return f"{index}-{slug}"


def humanize(value: Any) -> str:
    return str(value or "not assessed").replace("_", " ")


def counted(count: int, singular: str, plural: str | None = None) -> str:
    return f"{count} {singular if count == 1 else (plural or singular + 's')}"


def load(path: Path) -> dict[str, Any]:
    value = strict_json_load(path)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def required_text(mapping: dict[str, Any], key: str, context: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}.{key} must be a non-empty string")
    return value.strip()


def optional_text(mapping: dict[str, Any], key: str, context: str) -> str:
    value = mapping.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{context}.{key} must be a string or null")
    return value.strip()


def string_list(mapping: dict[str, Any], key: str, context: str) -> list[str]:
    value = mapping.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{context}.{key} must be an array")
    output: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{context}.{key}[{index}] must be a non-empty string")
        output.append(item.strip())
    return output


def _iso_date(value: Any, context: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"{context} must be a valid ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{context} must be a valid ISO date (YYYY-MM-DD)") from exc


def _https_url(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context} must be a non-empty HTTPS URL")
    candidate = value.strip()
    try:
        parsed = urlsplit(candidate)
    except ValueError as exc:
        raise ValueError(f"{context} must be a valid HTTPS URL") from exc
    if parsed.scheme != "https" or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"{context} must use HTTPS and include a host")
    return candidate


def validate_current_venue_fit(
    venue: dict[str, Any],
    journal_requested: bool,
    *,
    current_date: date | None = None,
) -> list[dict[str, Any]]:
    """Enforce the current opt-in venue contract, including live-evidence safety."""
    if not isinstance(venue, dict):
        raise ValueError("evidence/writing.json.venue_fit must be an object")
    status = venue.get("status")
    if journal_requested and status not in {"assessed", "bounded"}:
        raise ValueError("requested journal_fit requires venue_fit.status assessed or bounded")
    if not journal_requested and status != "not_requested":
        raise ValueError("unrequested journal_fit requires venue_fit.status not_requested")
    raw_candidates = venue.get("candidates")
    raw_finding_ids = venue.get("finding_ids")
    if not isinstance(raw_candidates, list):
        raise ValueError("evidence/writing.json.venue_fit.candidates must be an array")
    if not isinstance(raw_finding_ids, list):
        raise ValueError("evidence/writing.json.venue_fit.finding_ids must be an array")
    if not journal_requested:
        if venue.get("as_of_date") is not None or raw_candidates or raw_finding_ids:
            raise ValueError(
                "unrequested journal_fit must not retain dated, candidate, or finding payload"
            )
        return []

    today = current_date or date.today()
    raw_as_of_date = venue.get("as_of_date")
    assessment_date = None
    if raw_as_of_date is not None:
        assessment_date = _iso_date(
            raw_as_of_date,
            "evidence/writing.json.venue_fit.as_of_date",
        )
        if assessment_date > today:
            raise ValueError("venue_fit.as_of_date cannot be later than the current date")
    if status == "assessed" and (assessment_date is None or not raw_candidates):
        raise ValueError("assessed journal_fit requires an as_of_date and at least one candidate")

    candidates: list[dict[str, Any]] = []
    evidence_cutoff = assessment_date or today
    for index, candidate in enumerate(raw_candidates):
        context = f"evidence/writing.json.venue_fit.candidates[{index}]"
        if not isinstance(candidate, dict):
            raise ValueError(f"{context} must be an object")
        _https_url(candidate.get("official_scope_url"), f"{context}.official_scope_url")
        comparator_urls = candidate.get("recent_comparator_urls")
        if not isinstance(comparator_urls, list):
            raise ValueError(f"{context}.recent_comparator_urls must be an array")
        for url_index, url in enumerate(comparator_urls):
            _https_url(url, f"{context}.recent_comparator_urls[{url_index}]")
        evidence_date = _iso_date(candidate.get("evidence_date"), f"{context}.evidence_date")
        if evidence_date > evidence_cutoff:
            raise ValueError(
                f"{context}.evidence_date cannot be later than the venue assessment/current date"
            )
        candidates.append(candidate)
    return candidates


def finding_rows(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    value = ledger.get("findings")
    if not isinstance(value, list):
        raise ValueError("findings.json.findings must be an array")
    rows: list[dict[str, Any]] = []
    for index, row in enumerate(value):
        if not isinstance(row, dict):
            raise ValueError(f"findings.json.findings[{index}] must be an object")
        rows.append(row)
    return rows


def finding_context(row: dict[str, Any]) -> str:
    finding_id = row.get("id")
    return f"finding {finding_id}" if isinstance(finding_id, str) and finding_id else "finding <unknown>"


def clean_join(*values: Any) -> str:
    parts: list[str] = []
    for value in values:
        text = one_line(drop_pdf_markers(str(value or "")))
        if text and text not in parts:
            parts.append(text)
    return " ".join(parts)


# One rule decides whether a sentence only repeats another. This file uses it to
# join the repair and Concern fields, which the ledger keeps separate, and
# validate_review.py uses it to report a repeated recommendation. Losing a real
# instruction is worse than some repetition, so any doubt keeps the sentence.
_DEDUP_STOPWORDS = frozenset("""
a an the and but that this these those of to in on at by for with from as is are was were be been being it its into
onto so such also do does did done should would must will shall their there they them our we us you your his her
""".split())
# "Explain how the instrument was chosen" and "Explain why" ask for two things.
_QUESTION_WORDS = frozenset("which who whom whose what how why".split())
# Conditions, options and negations. Two sentences say the same only if these agree.
_LIMITING_WORDS = frozenset("""
if unless otherwise when whenever where wherever until once provided assuming optional optionally ideally preferably
alternatively instead rather except excluding without out only not no nor never neither cannot non or either
""".split())
# Words after which a longer sentence adds a step. After any other word, such as
# "for" or "by", it asks for something narrower: "Report the mean by region" does
# not ask for the mean itself.
_ADDED_STEP_WORDS = frozenset({"and", "but", "so"})
# Words that add nothing when only one of two sentences has them ("the same rule").
_FILLER_WORDS = frozenset({"same", "text"})
# Verbs and nouns that name the same step. Different steps, such as reporting,
# adding, comparing and checking a number, stay apart.
_DEDUP_SYNONYMS = {
    **dict.fromkeys(("replace", "correct", "substitute", "rewrite", "revise", "fix", "amend", "edit"), "change"),
    **dict.fromkeys(("delete", "drop", "withdraw", "omit", "cut"), "remove"),
    **dict.fromkeys(("report", "present", "display"), "show"),
    **dict.fromkeys(("reproduce", "regenerate"), "rebuild"),
    **dict.fromkeys(("recompute", "re-estimate", "reestimate"), "rerun"),
    **dict.fromkeys(("audit", "verify", "inspect", "confirm"), "check"),
    **dict.fromkeys(("assertion", "statement"), "claim"),
    "include": "add",
    "reconcile": "synchronize",
}
# A sentence ends at ., ! or ? (optionally followed by a closing quote or
# bracket) and whitespace, when the next sentence starts with a capital letter,
# an opening quote or a bracket. Sentences rarely start with a digit, so a
# locator such as "Sec. 3" or "p. 7" is never split. An English sentence may end
# with a Chinese quotation ("…唯一。” Then …"). The sentences inside a quotation
# stay together, because the paper's words must not be merged.
_SENTENCE_BREAK_CANDIDATE = re.compile(r"[.!?。！？][”’\"')\]」』）]*\s+(?=[A-Z“‘\"(\[])")
# Abbreviations that end with a period but do not end a sentence (compared
# case-insensitively, without the final period).
_NON_TERMINAL_ABBREVIATIONS = frozenset("""
al e.g i.e cf vs viz approx resp ca fig figs eq eqs eqn sec secs sect ch chap app apps tab tabs col cols
p pp no nos vol vols prop props thm thms lem lemma cor def defs ass assn rem ex obs para fn n nn ref refs
dr mr mrs ms prof st jr sr
""".split())
_QUOTED = re.compile(
    "“([^”]+)”|‘([^’]+)’|\"([^\"]+)\"|(?<![A-Za-z0-9])'([^']+)'(?![A-Za-z0-9])"
)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_INLINE_MATH = re.compile(r"\$([^$]+)\$")
# Words with their hyphens, signed numbers, and symbols that change a meaning.
_DEDUP_TOKEN = re.compile(
    r"[^\W\d_](?:[^\W_]|['-])*|(?<![\w)])[-+±]?\d+(?:[.,]\d+)*|\d+(?:[.,]\d+)*|[<>≤≥≠=±×+*/^%]"
)
# "Change that to which": the function words are what the sentence is about.
_FUNCTION_WORD = "(?:" + "|".join(sorted(_DEDUP_STOPWORDS | _LIMITING_WORDS | _QUESTION_WORDS)) + ")"
_CORRECTS_FUNCTION_WORD = re.compile(
    rf"\b{_FUNCTION_WORD}\s+(?:to|with|by|for)\s+{_FUNCTION_WORD}\b", re.IGNORECASE,
)


def _dedup_stem(word: str) -> str:
    for suffix in ("ations", "ation", "ings", "ing", "edly", "ed", "es", "s", "ly"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _dedup_tokens(text: str) -> list[str]:
    """Lower-case words, numbers and symbols of *text* in order."""
    found = _DEDUP_TOKEN.findall(text.lower().replace("’", "'").replace("−", "-"))
    tokens = [token.strip("'-") if token[0].isalpha() else token.replace(",", "") for token in found]
    return ["not" if token == "cannot" or token.endswith("n't") else token for token in tokens]


def _folded(token: str) -> str:
    return _dedup_stem(_DEDUP_SYNONYMS.get(token, token))


def content_words(text: str) -> list[str]:
    """Content words of *text* in order: stemmed, synonym-folded words and numbers."""
    return [_folded(token) for token in _dedup_tokens(text) if token not in _DEDUP_STOPWORDS]


def anchors(text: str) -> set[str]:
    """Specific tokens a restatement would not add: numbers, quoted strings, identifiers.

    Identifiers are all-capital tokens (``DOI``, ``TWFE``, ``F``, the ``A`` of
    ``Panel A``), tokens that mix letters and digits (``2SLS``, ``H1``), inline
    mathematics, single letters other than the article, and tokens with an
    underscore or backslash. A single letter that starts a sentence is not an
    identifier.
    """
    found: set[str] = set()
    for match in _QUOTED.finditer(text):
        quoted = next(group for group in match.groups() if group is not None)
        found.add("q:" + " ".join(quoted.lower().split()))
    found.update("n:" + number.replace(",", "") for number in _NUMBER.findall(text))
    found.update("m:" + "".join(formula.split()) for formula in _INLINE_MATH.findall(text))
    for sentence in split_sentences(text) or [text]:
        tokens = re.findall(r"[\w\\][\w\\.'{}^-]*", sentence)
        for position, token in enumerate(tokens):
            token = token.rstrip(".'-")
            if not token:
                continue
            has_letter = any(character.isalpha() for character in token)
            identifier = (
                "_" in token or "\\" in token
                or (has_letter and any(character.isdigit() for character in token))
                or (has_letter and len(token) == 1 and token != "a" and position > 0)
                or (len(token) > 1 and token.upper() == token and token.lower() != token)
            )
            if identifier:
                found.add("i:" + token)
    return found


def split_sentences(text: str) -> list[str]:
    text = " ".join(text.split())
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_BREAK_CANDIDATE.finditer(text):
        before = text[start:match.start()]
        last = re.search(r"([A-Za-z][A-Za-z.]*)$", before)
        if last:
            word = last.group(1)
            if (len(word) == 1 and word.isupper()) or word.lower() in _NON_TERMINAL_ABBREVIATIONS:
                continue
        sentences.append(text[start:match.end()].strip())
        start = match.end()
    sentences.append(text[start:].strip())
    return [sentence for sentence in sentences if sentence]


def restates(sentence: str, other: str) -> bool:
    """Say whether *other* already says everything that *sentence* says.

    It does when *other* starts with the content words of *sentence*, in the
    same order, has the same conditions and negations and every number, quoted
    string and identifier, and then ends or goes on with a further step. A
    request for the rural sample therefore never restates the same request for
    the full sample, or for no named sample.
    """
    if sentence.split() == other.split():
        return True
    words, raw, raw_other = content_words(sentence), _dedup_tokens(sentence), _dedup_tokens(other)
    if (
        not words or not raw_other
        or anchors(sentence) - anchors(other)
        or _LIMITING_WORDS.intersection(raw) != _LIMITING_WORDS.intersection(raw_other)
    ):
        return False
    if len(words) == 1 or _CORRECTS_FUNCTION_WORD.search(sentence):
        # A correction of function words, such as "Change the the to the", must
        # find them all in the other sentence. Deleting is one way to change.
        if raw[-1] != raw_other[-1] or not set(raw[1:]) - {"to"} <= set(raw_other):
            return False
        if words == ["change"] and "remove" in content_words(other):
            return True
    raw_other = [token for token in raw_other if token not in _FILLER_WORDS or token in raw]
    places = [index for index, token in enumerate(raw_other) if token not in _DEDUP_STOPWORDS][:len(words)]
    if [_folded(raw_other[index]) for index in places] != words:
        return False
    # "To the appendix" is not "from the appendix", and "with and without
    # controls" asks for more than "without controls".
    matched = raw_other[:places[-1] + 1]
    if ("from" in raw) != ("from" in matched) or ("without" in raw and "with" in raw and "with" not in matched):
        return False
    # "Report the sample" is not part of "Report the sample size". "Also report
    # the sample of towns" asks for a second thing.
    following = raw_other[places[-1] + 1:]
    return not following or (following[0] in _ADDED_STEP_WORDS and "also" not in set(raw_other) - set(raw))


def merge_sentences(
    sentences: list[str], *, kept: list[str] | None = None, said: list[str] | None = None,
) -> list[str]:
    """Return *kept* and *sentences* without the ones that restate another.

    A sentence that only repeats one in *said* or an earlier one is left out.
    One that says all of an earlier sentence and more takes its place.
    """
    result = list(kept or [])
    for sentence in sentences:
        if any(restates(sentence, earlier) for earlier in [*(said or []), *result]):
            continue
        shorter = [index for index, earlier in enumerate(result) if restates(earlier, sentence)]
        if shorter:
            result[shorter[0]] = sentence
            result = [item for index, item in enumerate(result) if index not in shorter[1:]]
        else:
            result.append(sentence)
    return result


def merge_repair(what: str, how: str) -> str:
    """State one repair: every distinct sentence of the two texts, once."""
    return " ".join(merge_sentences(split_sentences(what) + split_sentences(how)))


def display_evidence(row: dict[str, Any]) -> dict[str, Any]:
    context = finding_context(row)
    evidence_rows = row.get("evidence")
    if not isinstance(evidence_rows, list) or not evidence_rows:
        raise ValueError(f"{context}.evidence must contain at least one evidence object")
    for index, evidence in enumerate(evidence_rows):
        if not isinstance(evidence, dict):
            raise ValueError(f"{context}.evidence[{index}] must be an evidence object")
    display_id = row.get("display_evidence_id")
    if isinstance(display_id, str):
        for evidence in evidence_rows:
            if isinstance(evidence, dict) and evidence.get("id") == display_id:
                return evidence
        raise ValueError(f"{context}.display_evidence_id does not reference its evidence")
    if isinstance(evidence_rows[0], dict):
        return evidence_rows[0]
    raise ValueError(f"{context}.evidence[0] must be an object")


def evidence_text(row: dict[str, Any]) -> str:
    context = finding_context(row)
    evidence_rows = [display_evidence(row)]
    for index, evidence in enumerate(evidence_rows):
        if not isinstance(evidence, dict):
            raise ValueError(f"{context}.evidence[{index}] must be an object")
        if isinstance(evidence.get("content"), str):
            value = evidence["content"].strip()
            if value:
                return value
        if (
            evidence.get("type") == "absence_scope"
            and isinstance(evidence.get("scope_checked"), str)
            and evidence.get("scope_checked", "").strip()
        ):
            return "No responsive material was found in the checked scope: " + evidence["scope_checked"].strip()
    raise ValueError(f"{context}.evidence has no displayable content or checked absence scope")


def _is_absence(evidence: Any) -> bool:
    return isinstance(evidence, dict) and (
        evidence.get("type") == "absence_scope"
        or evidence.get("representation") == "checked_absence"
    )


def quote(value: str) -> str:
    return "\n".join("> " + line if line else ">" for line in value.splitlines())


AUTHOR_EVIDENCE_PREFIXES = (
    "[Rendered transcription]",
    "[Reviewer observation]",
    "[Reviewer comparison]",
    "[Figure observation]",
    "[Table observation]",
    "[Checked absence]",
    "[Computation]",
)


def _without_prefix(content: str) -> str:
    for prefix in AUTHOR_EVIDENCE_PREFIXES:
        if content.startswith(prefix):
            return content[len(prefix):].lstrip()
    return content


def absence_statement(row: dict[str, Any], shown: str) -> str:
    """Say in plain words what the paper leaves out, unless *shown* says it already.

    The search behind the statement is in evidence/verification.md.
    """
    displayed = display_evidence(row)
    sentences = [
        sentence
        for evidence in row.get("evidence", [])
        if _is_absence(evidence) and evidence is not displayed
        for sentence in split_sentences(_without_prefix(str(evidence.get("content") or "").strip()))
    ]
    return " ".join(merge_sentences(sentences, said=split_sentences(shown)))


def relevant_evidence(row: dict[str, Any]) -> str:
    """Print the displayed evidence, then what the paper leaves out, if the comment says so."""
    shown = displayed_passage(row)
    return "\n\n".join(part for part in (shown, absence_statement(row, shown)) if part)


def displayed_passage(row: dict[str, Any]) -> str:
    """Render evidence without exposing internal provenance tokens.

    Canonical ``representation`` metadata—not bracketed prose—carries the
    provenance contract. Source excerpts retain Markdown quotation semantics;
    reviewer-created observations, comparisons, computations, and absence
    notes render as ordinary evidence notes so they cannot be mistaken for
    manuscript quotations.
    """
    displayed = display_evidence(row)
    content = _without_prefix(drop_pdf_markers(evidence_text(row)))
    representation = displayed.get("representation")
    if representation in {
        "reviewer_observation",
        "composite_comparison",
        "checked_absence",
        "computed_result",
    }:
        return content
    if representation == "verbatim":
        # A verbatim excerpt copied from a PDF text layer keeps the line breaks
        # of the typeset page. Rejoin those lines into running prose so a
        # quotation reads as the sentence it is; blank-line paragraph breaks
        # survive. A line that ends in a hyphen before a lowercase letter is
        # joined without a space and keeps the hyphen ("labor-market"), since
        # the text layer cannot tell a compound from a soft hyphen.
        content = content.replace("\r\n", "\n").replace("\r", "\n")
        content = re.sub(r"(?<=\w-)[ \t]*(?<!\n)\n(?!\n)[ \t]*(?=[a-z])", "", content)
        content = join_lines(content)
    return quote(content)


def heading_location(value: str) -> str:
    """Keep the comment-title colon unique and easy to scan.

    Evidence locators often contain their own colon (for example,
    ``Section 3.4: sample exclusions``).  Rendering that value immediately
    before the title delimiter produces a visually noisy triple-part heading.
    Preserve the locator wording while using an em dash inside it, leaving the
    requested ``location: comment title`` structure unambiguous.
    """
    normalized = " ".join(value.split()).strip(" :")
    if re.fullmatch(r"\d+(?:\.\d+)*", normalized):
        normalized = f"Section {normalized}"
    return re.sub(r"\s*[:：]\s*", " — ", normalized)


def reader_facing_locator(
    canonical_locator: str,
    context: str,
    reader_locator: Any = None,
) -> str:
    """Return a readable location without weakening canonical provenance.

    ``canonical_locator`` may be the exact source-manifest locator needed for
    anchor reconciliation.  A separately supplied ``reader_locator`` is the
    preferred display label.  When it is absent, ordinary prose locators pass
    through unchanged and PDF ingestion locators reduce deterministically to
    their page.  Any other machine locator fails closed instead of leaking an
    ID or inventing a location.
    """
    if not isinstance(canonical_locator, str) or not canonical_locator.strip():
        raise ValueError(f"{context} must provide a non-empty canonical locator")
    explicit = reader_locator is not None
    if explicit and (not isinstance(reader_locator, str) or not reader_locator.strip()):
        raise ValueError(f"{context}.reader_locator must be a non-empty string when provided")
    candidate = " ".join(
        (reader_locator if explicit else canonical_locator).split()
    ).strip(" ,;:")
    if not AUDIT_LOCATOR_TOKEN.search(candidate):
        return candidate
    if explicit:
        raise ValueError(
            f"{context}.reader_locator contains internal source provenance; "
            "use a section, exhibit, paragraph, equation, or page label"
        )
    page_match = PDF_PAGE_LOCATOR.search(canonical_locator)
    if page_match:
        page = page_match.group(1) or page_match.group(2)
        return f"PDF p. {int(page)}"
    raise ValueError(
        f"{context} contains an internal source locator that cannot be displayed safely; "
        "provide reader_locator while retaining locator for canonical provenance"
    )


def assert_author_facing_markdown_safe(markdown: str, context: str) -> None:
    """Fail closed if visible report copy contains ingestion provenance."""
    visible = HTML_COMMENT.sub("", markdown)
    match = VISIBLE_AUDIT_PROVENANCE.search(visible)
    if match:
        nearby = " ".join(visible[max(0, match.start() - 60):match.end() + 60].split())
        headings = re.findall(r"^#{1,6} +(.+)$", visible[:match.start()], re.MULTILINE)
        place = f" under {headings[-1].strip()!r}" if headings else ""
        raise ValueError(
            f"{context} exposes an internal source, anchor, block, bounding-box, "
            f"or audit locator in visible prose{place}: {match.group(0)!r} in \"...{nearby}...\""
        )


def repair_fields(row: dict[str, Any]) -> tuple[str, str]:
    """Return the two texts that Suggestions prints: the repair, and how to do it."""
    fix = row.get("fix")
    context = finding_context(row)
    if not isinstance(fix, dict):
        raise ValueError(f"{context} must contain a structured fix object at .fix")
    what = optional_text(row, "minimum_repair", context) or optional_text(fix, "what", f"{context}.fix")
    how = optional_text(fix, "how", f"{context}.fix")
    if not what and not how:
        raise ValueError(f"{context}.fix must provide what or how for Suggestions")
    return what, how


def constructive_feedback(row: dict[str, Any]) -> str:
    """Render one author-facing recommendation from the structured repair fields.

    ``fix.what`` and ``fix.how`` remain separate in the canonical ledger because
    the fix plan and resolution checks need their distinct meanings.  Reports
    should not make authors read the same recommendation twice, however, so the
    two values are combined here and a sentence that only repeats another is
    left out.
    """
    return merge_repair(*repair_fields(row))


def repair_overlap(row: dict[str, Any]) -> list[str]:
    """Say which repair sentences the report leaves out, and which look alike.

    The generator keeps a sentence when in doubt. Only the reviewer can merge
    two sentences that ask for the same thing in different words.
    """
    what, how = repair_fields(row)
    written = split_sentences(what) + split_sentences(how)
    printed = merge_sentences(written)
    notes = [
        f"the report leaves out {sentence!r}, because another repair sentence says it"
        for sentence in dict.fromkeys(written) if sentence not in printed
    ]
    for index, sentence in enumerate(printed):
        words = set(content_words(sentence))
        for earlier in printed[:index]:
            others = set(content_words(earlier))
            shared = len(words & others)
            shorter = min(len(words), len(others))
            if (shared >= 4 and shared >= 0.6 * shorter) or 2 <= shared == shorter:
                notes.append(
                    f"the report prints both {earlier!r} and {sentence!r}; "
                    "if they ask for the same step, state it once"
                )
    return notes


def restated_concern_removed(issue: str, *fields: str) -> str:
    """Join the Concern fields, dropping sentences that restate the Issue or each other.

    The first Concern sentence is always kept.
    """
    sentences = [sentence for field in fields for sentence in split_sentences(field or "")]
    return " ".join(merge_sentences(sentences[1:], kept=sentences[:1], said=split_sentences(issue)))


# "The design supports X; it does not identify Y." The ledger needs that sentence
# for every finding. Printed under every comment, it becomes a refrain.
_CONTRAST = re.compile(
    r"(?:;|,? but|,? yet) (?:but |yet )?"
    r"(?:it|they|this|that|these|those|the (?:paper|text|manuscript|evidence|data|design|results?)) "
    r"(?:cannot|(?:do|does|did|is|are|can|could)(?: not|n[’']t))\b",
    re.IGNORECASE,
)
# Words of the formula itself. They say nothing about the paper.
_CONTRAST_STOCK = frozenset(content_words(
    "establish show demonstrate prove give provide support reveal imply say identify isolate separate "
    "determine generate test measure estimate define contain need information evidence text paper manuscript "
    "result number itself alone yet still because about among any all one two"
))


def _same_word(word: str, others: frozenset[str] | set[str]) -> bool:
    """Match stems loosely: "estim" and "estimate" are one word."""
    return word in others or any(
        min(len(word), len(other)) >= 4 and (word.startswith(other) or other.startswith(word))
        for other in others
    )


def _new_words(text: str, said: str) -> tuple[int, int]:
    """Count the content words of *text* that *said* lacks, and its content words in all."""
    known = set(content_words(said.replace("-", " ")))
    own = [
        word for word in content_words(text.replace("-", " "))
        if word not in _LIMITING_WORDS | _QUESTION_WORDS and not _same_word(word, _CONTRAST_STOCK)
    ]
    return sum(not _same_word(word, known) for word in own), len(own)


def added_boundary(row: dict[str, Any]) -> str:
    """Return the part of ``evidence_boundary`` that a major comment does not say already.

    Only the stock contrast is left out there, and only when what it rules out
    is in the comment already. A sentence with a new point is printed. In a
    minor or editing comment the field only reassures the author, so it stays
    in findings.json.
    """
    context = finding_context(row)
    boundary = optional_text(row, "evidence_boundary", context)
    concern = [optional_text(row, name, context) for name in ("why_it_matters", "reader_effect")]
    if not boundary or not any(concern):
        return boundary
    if row.get("severity") in {"minor", "info"} or row.get("report_channel") == "writing":
        return ""
    said = " ".join([
        optional_text(row, "title", context), optional_text(row, "issue", context), *concern,
        evidence_text(row), constructive_feedback(row),
    ])
    kept: list[str] = []
    for sentence in split_sentences(boundary):
        contrast = _CONTRAST.search(sentence)
        if contrast and not anchors(sentence) - anchors(said):
            new, total = _new_words(sentence[contrast.start():], said)
            if not new or (new == 1 and total > 2):
                continue
        kept.append(sentence)
    return " ".join(kept)


def concern_text(row: dict[str, Any]) -> str:
    """The Concern as the reports print it."""
    context = finding_context(row)
    return restated_concern_removed(
        optional_text(row, "issue", context),
        optional_text(row, "why_it_matters", context),
        optional_text(row, "reader_effect", context),
        added_boundary(row),
    )


def closes_on_contrast(row: dict[str, Any]) -> bool:
    """Say whether the printed Concern ends in "it shows X; it does not show Y"."""
    sentences = split_sentences(concern_text(row))
    return bool(sentences and _CONTRAST.search(sentences[-1]))


def names_location(text: str, location: str) -> bool:
    """Say whether *text* names *location*: "Table 1" or "表1", but not "Table 10" or "Table 1.2"."""
    named = whole_phrase(place_in_english(location)) + r"(?!\.\d)"
    return bool(re.search(named, place_in_english(text), re.IGNORECASE))


_NUMBERED_SECTION = re.compile(r"\b(?:Section|Appendix) (?:\d+|[A-Z]+)(?:\.\d+)*\b(?!\.\d)")
_PAGE_NUMBER = re.compile(r"\bp\. ?(\d+)")


def with_sections(review_dir: Path, ledger: dict[str, Any]) -> dict[str, Any]:
    """Add the section to displayed evidence that gives only an exhibit or a page.

    It comes from the locator of the evidence's own anchor, or else from the
    one section in evidence/coverage.json that holds the anchor. The ledger on
    disk does not change.
    """
    def rows(name: str, key: str) -> list[dict[str, Any]]:
        path = review_dir / "evidence" / name
        values = load(path).get(key) if path.is_file() else None
        return [value for value in values if isinstance(value, dict)] if isinstance(values, list) else []

    anchors = {row.get("id"): str(row.get("locator") or "") for row in rows("source-manifest.json", "anchors")}
    units = [
        (str(row.get("label") or ""), row.get("anchor_ids") or []) for row in rows("coverage.json", "units")
        if row.get("type") in {"section", "subsection", "appendix"}
    ]

    def section_of(evidence: dict[str, Any], page: Any) -> str:
        for anchor in [evidence.get("anchor_id"), *(evidence.get("anchor_ids") or [])]:
            locator = anchors.get(anchor, "")
            printed_page = _PAGE_NUMBER.search(locator)
            if isinstance(page, int) and printed_page and int(printed_page.group(1)) != page:
                continue
            if named := _NUMBERED_SECTION.search(locator):
                return named.group()
            holders = [label for label, held in units if anchor in held]
            # A single unit for the whole paper does not say where to look.
            if len(holders) == 1 and len(units) > 1:
                return re.split(r"[,:]", holders[0])[0].strip()
        return ""

    findings = []
    for row in finding_rows(ledger):
        try:
            evidence = display_evidence(row)
        except ValueError:
            evidence = {}  # The report generator names this mistake.
        locator = evidence.get("locator")
        if isinstance(locator, dict) and not locator.get("section") and (
            section := section_of(evidence, locator.get("page"))
        ):
            located = {**evidence, "locator": {**locator, "section": section}}
            row = {**row, "evidence": [located if item is evidence else item for item in row["evidence"]]}
        findings.append(row)
    return {**ledger, "findings": findings}


def comment_location(row: dict[str, Any]) -> list[str]:
    """Return the section, exhibit and page of the displayed evidence, without repeats."""
    context = f"{finding_context(row)}.evidence[0].locator"
    locator = display_evidence(row).get("locator")
    if not isinstance(locator, dict):
        raise ValueError(f"{context} must be an object")
    section, exhibit, page = (locator.get(name) for name in ("section", "exhibit", "page"))
    parts: list[str] = []
    if not section and not exhibit and not page:
        # The title and the abstract stand outside the sections. Another first
        # entry in the list of places need not be where the evidence sits.
        first = str(next(iter(row.get("related_locations") or []), "")).split(":", 1)[0].strip()
        section = locator.get("file") or (first if first in {"Title", "Abstract"} else "Manuscript")
    if section:
        if not isinstance(section, str):
            raise ValueError(f"{context} values must be strings")
        parts.append(heading_location(reader_facing_locator(section, context)))
    if exhibit:
        if not isinstance(exhibit, str):
            raise ValueError(f"{context} values must be strings")
        try:
            label = re.sub(r"\s*[:：]\s*", " — ", reader_facing_locator(exhibit, context))
        except ValueError:
            if not parts:
                raise
        else:
            if not any(names_location(part, label) for part in parts):
                parts.append(label)
    if isinstance(page, int) and not re.search(r"\bpp?\. ?\d", " ".join(parts)):
        # The page of the PDF file. A journal article prints another number.
        parts.append(f"PDF p. {page}")
    return parts


# In a title, these words mean the part of the paper. "Results" or "Data" need not:
# "The results depend on trimming" does not say where to look.
_PLAIN_PLACES = frozenset({"title", "abstract", "introduction", "conclusion", "conclusions"})


def comment_heading(row: dict[str, Any], title: str) -> str:
    """Join location and title, without a location that the title names itself.

    A page alone is a poor start, so it keeps the place that the title repeats.
    """
    location = comment_location(row)
    parts = []
    for part in location:
        place = place_in_english(part).lower()
        says_where = place in _PLAIN_PLACES or any(character.isdigit() for character in place)
        if not (says_where and names_location(title, part)):
            parts.append(part)
    if len(parts) == 1 and re.fullmatch(r"PDF p\. \d+", parts[0]):
        parts = location
    return f"{', '.join(parts)}: {title}" if parts else title


# A line of an evidence note that would be read as part of the report's own layout.
_COMMENT_LAYOUT_LINE = re.compile(
    r"^(?:## |### \d+\. |\*\*(?:Issue|Relevant text|Concern|Suggestions|Status)\*\*:).*$", re.MULTILINE,
)


def detail_block(number: int, row: dict[str, Any]) -> str:
    context = finding_context(row)
    finding_id = required_text(row, "id", context)
    issue = " ".join(required_text(row, "issue", context).split())
    displayed = display_evidence(row)
    title = optional_text(row, "title", context) or issue
    if "\n" in title:
        raise ValueError(f"{context}.title must be one line, because it is the heading of its comment")
    concern = concern_text(row)
    if not concern:
        raise ValueError(f"{context} must provide why_it_matters or reader_effect")
    evidence = relevant_evidence(row)
    if layout := _COMMENT_LAYOUT_LINE.search(evidence):
        raise ValueError(
            f"{context} evidence {displayed.get('id')} content has a line that looks like a heading "
            f"or field of the report: {layout.group(0)[:60]!r}; write it as part of a sentence"
        )
    lines = [
        f"### {number}. {comment_heading(row, title)}",
        f"<!-- finding_id: {finding_id} -->",
        "",
        f"**Issue**: {issue}",
        "",
        "**Relevant text**:",
        evidence,
        "",
        f"**Concern**: {concern}",
        "",
        f"**Suggestions**: {constructive_feedback(row)}",
    ]
    lines.extend(["", "**Status**: [Pending]"])
    return "\n".join(lines)


def active_rows(ledger: dict[str, Any], channel: str) -> list[dict[str, Any]]:
    rows = [
        row for row in finding_rows(ledger)
        if row.get("status") not in {"dismissed", "resolved"}
        and row.get("severity") in {"critical", "major", "minor", "info"}
        and row.get("report_channel", "substance") == channel
    ]
    # Current ledgers must encode this order in importance_rank. Keep the
    # projection defensive as well so a stale or legacy rank can never place a
    # lower-severity comment ahead of a critical one in an author report.
    return sorted(rows, key=lambda row: (
        SEVERITY_ORDER.get(str(row.get("severity")), 99),
        DECISION_ROLE_ORDER.get(str(row.get("decision_role")), 99),
        row.get("importance_rank", 10**9),
        str(row.get("id") or ""),
    ))


def comment_numbers(ledger: dict[str, Any], channel: str = "substance") -> dict[str, int]:
    """The number that each comment carries in the referee report or the editing comments."""
    return {
        str(row.get("id")): number
        for number, row in enumerate(active_rows(ledger, channel), start=1)
    }


def numbered(noun: str, numbers: list[int]) -> str:
    """Name numbered items in prose: "Comment 3", "Comments 1, 2 and 9"."""
    values = [str(number) for number in sorted(set(numbers))]
    if len(values) == 1:
        return f"{noun} {values[0]}"
    return f"{noun}s {', '.join(values[:-1])} and {values[-1]}"


def comment_list(numbers: list[int]) -> str:
    return numbered("Comment", numbers)


# Repairs whose outcome is not known yet. A critical error may also overturn a result.
_NEW_WORK = frozenset({"additional_analysis", "new_evidence", "redesign"})
_OPEN_REPAIRS = _NEW_WORK | {"unclear", "no_clear_fix"}


def only_contribution(rows: list[dict[str, Any]]) -> bool:
    """Say whether every comment is about what the paper adds, and none about its results."""
    return bool(rows) and all(row.get("critique_basis") == "contribution_or_positioning" for row in rows)


def principal_finding_ids(synthesis: dict[str, Any]) -> set[str]:
    return {
        finding_id for concern in synthesis.get("principal_concerns") or [] if isinstance(concern, dict)
        for finding_id in concern.get("finding_ids") or []
    }


def settle_first(ledger: dict[str, Any], synthesis: dict[str, Any]) -> set[str]:
    """Find the critical and major comments to settle before a number or a claim is reworded.

    Their repair can change the results: it needs new work, it corrects an error
    behind a principal concern, or another critical or major comment waits for it.
    A comment on the contribution leaves the results as they are, unless it asks for new work.
    """
    rows = {
        str(row.get("id")): row for row in active_rows(ledger, "substance")
        if row.get("severity") in {"critical", "major"}
    }
    principal = principal_finding_ids(synthesis)
    first: set[str] = set()
    for finding_id, row in rows.items():
        fix = row.get("fix") or {}
        first.update(set(fix.get("dependencies") or []) & set(rows))
        if row.get("repairability") in _NEW_WORK:
            first.add(finding_id)
        elif not only_contribution([row]) and (
            row.get("repairability") in _OPEN_REPAIRS
            or (row.get("severity") == "critical" and row.get("repairability") != "claim_narrowing")
            or (fix.get("strategy") == "correct_error" and finding_id in principal)
        ):
            first.add(finding_id)
    return first


def order_of_work(ledger: dict[str, Any], synthesis: dict[str, Any]) -> str:
    """Name the comments to settle first, unless there are no others."""
    first, numbers = settle_first(ledger, synthesis), comment_numbers(ledger)
    return comment_list([numbers[item] for item in first]) if first and len(first) < len(numbers) else ""


# What a repair takes, from the lightest to the heaviest.
REPAIR_SENTENCES = {
    "claim_narrowing": "The claims can be narrowed to meet {issues}.",
    "within_current_design": "{issues} can be corrected with the data or model in hand{outcome}.",
    "additional_analysis": "{issues} need{s} new analysis.",
    "unclear": "It is not yet clear how {issues} can be fixed.",
    "new_evidence": "{issues} need{s} evidence that the paper does not have.",
    "redesign": "{issues} need{s} a different design.",
    "no_clear_fix": "There is no clear way to fix {issues} in the present paper.",
}
_NEW_SOLUTION = re.compile(
    r"\bnew solution\b|\bre-solv(?:e|ed|ing)\b|\bsolv(?:e|ed|ing) (?:it )?again\b"
    r"|\bsolv(?:e|ed|ing) the (?:\w+ )?(?:model|transition|economy|equilibrium)\b",
    re.IGNORECASE,
)


def recommendation(posture_key: str, run: dict[str, Any] | None) -> str:
    """Name the recommendation, and say beside a missing one why there is none."""
    target = (run or {}).get("target")
    if (
        posture_key == "not_assessed" and isinstance(target, dict)
        and not str(target.get("venue") or "").strip() and target.get("tier") in {None, "unspecified"}
    ):
        return f"{POSTURE[posture_key]}, because no target journal was named"
    return POSTURE[posture_key]


def linked_rows(ledger: dict[str, Any], concerns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    linked = principal_finding_ids({"principal_concerns": concerns})
    return [row for row in active_rows(ledger, "substance") if row.get("id") in linked]


def corrected_outcome(ledger: dict[str, Any], concerns: list[dict[str, Any]]) -> str:
    """Warn that correcting an error does not promise the result that the paper reports."""
    serious = any(
        row.get("severity") in {"critical", "major"} and not only_contribution([row])
        for row in linked_rows(ledger, concerns)
    )
    return ", but the conclusion may have to change" if serious else ""


def repair_summary(ledger: dict[str, Any], synthesis: dict[str, Any]) -> str:
    """Say once for all principal concerns what their repairs take.

    A single concern of a review without a recommendation needs no such line:
    the technical verdict has just said it. Where a narrower claim has to wait
    for other comments on the same concern, the line names those comments.
    """
    concerns = [row for row in synthesis.get("principal_concerns") or [] if isinstance(row, dict)]
    first, comments = settle_first(ledger, synthesis), comment_numbers(ledger)
    grouped: dict[str, list[int]] = {}
    waiting: list[str] = []
    for index, concern in enumerate(concerns, start=1):
        context = f"synthesis.json.principal_concerns[{index - 1}]"
        repairability = required_text(concern, "repairability", context)
        if repairability not in REPAIR_SENTENCES:
            raise ValueError(f"{context}.repairability has unsupported value {repairability!r}")
        before = first.intersection(concern.get("finding_ids") or [])
        if repairability == "claim_narrowing" and before:
            waiting.append(
                f"For issue {index}, settle {comment_list([comments[item] for item in before])} "
                "before you narrow the claim."
            )
        else:
            grouped.setdefault(repairability, []).append(index)
    if len(concerns) == 1 and synthesis.get("review_posture") == "not_assessed":
        return ""
    sentences = [
        REPAIR_SENTENCES[repairability].format(
            issues=numbered("issue", numbers), s="s" if len(numbers) == 1 else "",
            outcome=corrected_outcome(ledger, [concerns[number - 1] for number in numbers]),
        )
        for repairability, numbers in grouped.items()
    ]
    return " ".join(sentence[:1].upper() + sentence[1:] for sentence in [*sentences, *waiting])


def unlisted_major_rows(ledger: dict[str, Any], synthesis: dict[str, Any]) -> list[dict[str, Any]]:
    """Critical and major comments that no part of the synthesis names."""
    named = principal_finding_ids(synthesis)
    named.update(string_list(synthesis, "other_major_finding_ids", "synthesis.json"))
    return [
        row for row in active_rows(ledger, "substance")
        if row.get("severity") in {"critical", "major"} and row.get("id") not in named
    ]


def set_aside_phrase(set_aside: Iterable[dict[str, Any]]) -> str:
    """Name the critical and major comments that the author set aside, if any."""
    severities = [row.get("severity") for row in set_aside if row.get("severity") in {"critical", "major"}]
    if not severities:
        return ""
    kind = " or ".join(sorted(set(severities)))
    return f"{counted(len(severities), kind + ' comment')} that the author set aside"


def set_aside_ground(synthesis: dict[str, Any], set_aside: Iterable[dict[str, Any]]) -> str:
    """Name the comments set aside by the author on which a Reject rests."""
    grounds = rejection_grounds(synthesis, set_aside)
    if not grounds:
        return ""
    also = "also " if synthesis.get("principal_concerns") else ""
    titles = "; ".join(required_text(row, "title", "comment set aside by the author") for row in grounds)
    return _sentence(f"The recommendation {also}rests on {set_aside_phrase(grounds)}: {titles}")


def no_blocking_issue(left_out: str) -> str:
    start = f"Apart from {left_out}, no issue" if left_out else "No issue"
    return f"{start} found in this review would prevent publication by itself."


def technical_verdict(
    ledger: dict[str, Any],
    synthesis: dict[str, Any],
    set_aside: Iterable[dict[str, Any]] = (),
) -> tuple[str, str]:
    """Say whether the main claim holds and what the paper needs, in two sentences.

    A review for no named journal records "Not assessed" as its recommendation.
    The author still needs the answer, and the principal concerns hold it. A
    major comment that the author set aside is no longer a concern of this
    review, but the paper may still contain the problem, so the verdict says so.
    A comment on the contribution alone does not put the main claim in doubt.
    """
    left_out = set_aside_phrase(set_aside)
    raw_concerns = synthesis.get("principal_concerns")
    if not isinstance(raw_concerns, list):
        return "", ""
    concerns = [row for row in raw_concerns if isinstance(row, dict)]
    if not concerns:
        verdict = (
            f"Apart from {left_out}, nothing in this review overturns the main claim."
            if left_out else "Nothing in this review overturns the main claim."
        )
        if synthesis.get("other_major_finding_ids") or unlisted_major_rows(ledger, synthesis):
            return verdict, "The major comments still call for changes."
        comments = active_rows(ledger, "substance") + active_rows(ledger, "writing")
        return verdict, "The comments ask for smaller corrections." if comments else ""
    decisive = [row for row in concerns if row.get("decision_effect") == "potentially_dispositive"]
    named = principal_finding_ids(synthesis) | set(synthesis.get("other_major_finding_ids") or [])
    if only_contribution([row for row in active_rows(ledger, "substance") if row.get("id") in named]):
        verdict = (
            "The main concern is what the paper adds, not whether its results hold." if len(concerns) == 1
            else "The main concerns are about what the paper adds, not whether its results hold."
        )
    elif all(only_contribution(linked_rows(ledger, [row])) for row in decisive):
        verdict = "The main claim is not yet fully supported."
    else:
        verdict = "The main claim is not yet supported."
    decisive = decisive or concerns
    order = list(REPAIR_SENTENCES)
    heavier = [row for row in decisive if row.get("repairability") != "claim_narrowing"]
    mixed = 0 < len(heavier) < len(decisive)
    needed = max(
        (str(row.get("repairability")) for row in decisive),
        key=lambda value: order.index(value) if value in order else -1,
    )
    concern_words = ("other " if mixed else "") + "main concern" + ("s" if len(heavier or decisive) > 1 else "")
    text = " ".join(f"{row.get('rationale')} {row.get('upgrade_condition')}" for row in decisive)
    new_work = "a new solution of its model" if _NEW_SOLUTION.search(text) else "new analysis"
    waits = any(row.get("id") in settle_first(ledger, synthesis) for row in linked_rows(ledger, decisive))
    needs = {
        "claim_narrowing": "The paper must narrow its claim, and the result may change." if waits
        else f"The claim can be narrowed to meet the {concern_words}.",
        "within_current_design": f"The {concern_words} can be corrected with the data or model in hand"
        f"{corrected_outcome(ledger, heavier)}.",
        "additional_analysis": f"The paper needs {new_work}, not only rewording, and the result may change.",
        "unclear": f"It is not yet clear how the {concern_words} can be fixed.",
        "new_evidence": "The paper needs new evidence or a narrower claim.",
        "redesign": "The paper needs a different design or a narrower claim.",
        "no_clear_fix": f"There is no clear way to fix the {concern_words} in the present paper.",
    }.get(needed, "")
    if mixed and needed == "additional_analysis":
        needs = f"The paper must narrow its claim and also needs {new_work}, and the result may change."
    elif mixed and needed not in {"new_evidence", "redesign"}:  # These two name the narrower claim.
        needs = f"The paper must narrow its claim. {needs}"
    return verdict, f"{needs} This assessment leaves out {left_out}.".strip() if left_out else needs


def opening_verdict(
    ledger: dict[str, Any], synthesis: dict[str, Any], set_aside: Iterable[dict[str, Any]],
) -> str:
    """Return the first lines of both READMEs. A recommendation already gives the verdict."""
    if synthesis.get("review_posture") == "not_assessed":
        return " ".join(technical_verdict(ledger, synthesis, set_aside)).strip()
    set_aside = list(set_aside)
    left_out = set_aside_phrase(set_aside)
    if not left_out:
        return ""
    total = sum(row.get("severity") in {"critical", "major"} for row in set_aside)
    ground = len(rejection_grounds(synthesis, set_aside))
    which = "it" if total == 1 else "them" if ground == total else f"{ground} of them"
    also = "also " if synthesis.get("principal_concerns") else ""
    return f"This review leaves out {left_out}" + (
        f", and the recommendation {also}rests on {which}." if ground else "."
    )


def canonical_manifest(
    review_dir: Path,
    ledger: dict[str, Any],
    include_writing: bool,
) -> dict[str, Any]:
    """Build the author-facing document index while preserving safe reader extras.

    Internal audits remain under supporting/evidence for later agents and
    validation; they are not promoted into the PDF or Review Desk navigation.
    An existing manifest may retain a deliberately author-facing overview,
    report, or plan, but never an internal audit merely because it is readable.
    """
    review_id = required_text(ledger, "review_id", "findings.json")
    documents: list[dict[str, Any]] = [
        {"id": "start-here", "title": "Start here", "group": "overview", "path": "README.md", "order": 0},
        {"id": "referee-report", "title": "Referee report", "group": "overview", "path": "report.md", "order": 10},
    ]
    run_path = review_dir / "run.json"
    run = load(run_path) if run_path.exists() else {}
    round_markdown = review_dir / "evidence" / "round-reconciliation.md"
    has_prior_round = run.get("prior_round") is not None
    if has_prior_round:
        if not round_markdown.is_file():
            raise ValueError(
                "run.json.prior_round requires evidence/round-reconciliation.md "
                "before report generation"
            )
        documents.append({
            "id": "round-progress",
            "title": "What changed since the prior review",
            "group": "overview",
            "path": "evidence/round-reconciliation.md",
            "order": 20,
        })
    elif round_markdown.exists():
        raise ValueError(
            "evidence/round-reconciliation.md requires run.json.prior_round"
        )
    if include_writing:
        documents.append({
            "id": "editing-comments",
            "title": "Editing comments",
            "group": "reports",
            "path": "editing-comments.md",
            "order": 10,
        })
    documents.append({
        "id": "revision-plan",
        "title": "Revision plan",
        "group": "plan",
        "path": "fix-plan.md",
        "order": 10,
    })

    canonical_paths = {row["path"] for row in documents} | {"editing-comments.md"}
    manifest_path = review_dir / "review-manifest.json"
    if manifest_path.exists():
        existing = load(manifest_path)
        rows = existing.get("documents")
        if not isinstance(rows, list):
            raise ValueError("review-manifest.json.documents must be an array")
        for index, row in enumerate(rows):
            context = f"review-manifest.json.documents[{index}]"
            if not isinstance(row, dict):
                raise ValueError(f"{context} must be an object")
            path = canonical_portable_path(required_text(row, "path", context))
            relative = Path(path)
            if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() != ".md":
                raise ValueError(f"{context}.path must be a safe package-relative Markdown path")
            if path in canonical_paths:
                continue
            if not (review_dir / relative).is_file():
                raise ValueError(f"{context}.path does not exist: {path}")
            group = required_text(row, "group", context)
            if group == "audit":
                continue
            if group not in {"overview", "reports", "plan"}:
                raise ValueError(f"{context}.group must be overview, reports, plan, or audit")
            order = row.get("order")
            if not isinstance(order, int) or isinstance(order, bool):
                raise ValueError(f"{context}.order must be an integer")
            documents.append({
                "id": required_text(row, "id", context),
                "title": required_text(row, "title", context),
                "group": group,
                "path": path,
                "order": order,
            })

    group_order = {"overview": 0, "reports": 1, "plan": 2, "audit": 3}
    documents.sort(key=lambda row: (
        group_order.get(row["group"], 9), row["order"], row["title"].lower(), row["path"]
    ))
    ids = [row["id"] for row in documents]
    paths = [row["path"] for row in documents]
    if len(ids) != len(set(ids)):
        raise ValueError("review-manifest.json would contain duplicate document IDs")
    if len(paths) != len(set(paths)):
        raise ValueError("review-manifest.json would contain duplicate document paths")
    return {"schema_version": "0.1", "review_id": review_id, "documents": documents}


def author_documents(review_dir: Path, include_writing: bool) -> list[tuple[str, str, str]]:
    """Return stable, human-readable package documents for the landing page."""
    documents: dict[str, tuple[str, str, str, int]] = {
        "README.md": ("Start here", "Overview", "README.md", 0),
        "report.md": ("Referee report", "Overview", "report.md", 10),
        "fix-plan.md": ("Revision plan", "Plan", "fix-plan.md", 10),
    }
    if include_writing:
        documents["editing-comments.md"] = (
            "Editing comments",
            "Reports",
            "editing-comments.md",
            10,
        )
    manifest_path = review_dir / "review-manifest.json"
    if manifest_path.exists():
        manifest = load(manifest_path)
        rows = manifest.get("documents")
        if not isinstance(rows, list):
            raise ValueError("review-manifest.json.documents must be an array")
        for index, row in enumerate(rows):
            context = f"review-manifest.json.documents[{index}]"
            if not isinstance(row, dict):
                raise ValueError(f"{context} must be an object")
            path = canonical_portable_path(required_text(row, "path", context))
            if Path(path).is_absolute() or ".." in Path(path).parts or not path.endswith(".md"):
                raise ValueError(f"{context}.path must be a safe package-relative Markdown path")
            if path == "editing-comments.md" and not include_writing:
                continue
            title = required_text(row, "title", context)
            raw_group = required_text(row, "group", context)
            if raw_group == "audit":
                continue
            group = raw_group.title()
            order = row.get("order")
            if not isinstance(order, int) or isinstance(order, bool):
                raise ValueError(f"{context}.order must be an integer")
            documents[path] = (title, group, path, order)
    group_order = {"Overview": 0, "Reports": 1, "Plan": 2}
    rows = [
        row for row in documents.values()
        if row[2] in {"README.md", "report.md"}
        or (row[2] == "editing-comments.md" and include_writing)
        or (review_dir / row[2]).exists()
        or row[2] == "fix-plan.md"
    ]
    rows.sort(key=lambda row: (group_order.get(row[1], 9), row[3], row[0].lower(), row[2]))
    return [(title, group, path) for title, group, path, _ in rows]


def source_coverage(run: dict[str, Any]) -> str:
    boundary = run.get("assessment_boundary")
    if not isinstance(boundary, dict):
        raise ValueError("run.json.assessment_boundary must be an object")
    sources = boundary.get("sources")
    if not isinstance(sources, list):
        raise ValueError("run.json.assessment_boundary.sources must be an array")
    counts: dict[str, int] = {}
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise ValueError(f"run.json.assessment_boundary.sources[{index}] must be an object")
        status = required_text(source, "status", f"run.json.assessment_boundary.sources[{index}]")
        counts[status] = counts.get(status, 0) + 1
    if not counts:
        return "no source files were recorded"
    return ", ".join(
        f"{counted(count, 'source')} {humanize(status)}"
        for status, count in sorted(counts.items())
    )


# Without an editing pass, "0 editing comments" would read as if the text were clean.
WRITING_NOT_CHECKED = "This review did not check the writing."
# A reader who gets only the report or the PDF does not see the README.
QUICK_REVIEW = "This is a quick review. It looks for the main problems and does not list every one."


def render_landing_page(
    review_dir: Path,
    ledger: dict[str, Any],
    synthesis: dict[str, Any],
    run: dict[str, Any],
    include_writing: bool,
) -> str:
    """Create the deterministic author entry point for a v0.3+ package."""
    posture_key = required_text(synthesis, "review_posture", "synthesis.json")
    if posture_key not in POSTURE:
        raise ValueError(f"synthesis.json.review_posture has unsupported value {posture_key!r}")
    concerns = synthesis.get("principal_concerns")
    if not isinstance(concerns, list):
        raise ValueError("synthesis.json.principal_concerns must be an array")
    substance = active_rows(ledger, "substance")
    writing = active_rows(ledger, "writing") if include_writing else []
    boundary = run.get("assessment_boundary")
    if not isinstance(boundary, dict):
        raise ValueError("run.json.assessment_boundary must be an object")
    capabilities = run.get("capabilities")
    if not isinstance(capabilities, dict):
        raise ValueError("run.json.capabilities must be an object")

    reading_order = [
        "1. Read the [referee report](report.md) for the overall assessment and publication risks.",
    ]
    next_number = 2
    if run.get("prior_round") is not None:
        reading_order.append(
            f"{next_number}. Review [what changed since the prior review]"
            "(evidence/round-reconciliation.md) for the independent recheck of earlier comments."
        )
        next_number += 1
    reading_order.append(
        f"{next_number}. Work through the [revision plan](fix-plan.md) in the order given."
    )
    next_number += 1
    if include_writing:
        reading_order.append(
            f"{next_number}. Use the [editing comments](editing-comments.md) for structure, "
            "terminology, mechanics, figures, and style."
        )

    set_aside = set_aside_comments(review_dir, run).values()
    verdict = opening_verdict(ledger, synthesis, set_aside)
    lines = [
        "# Start here: paper review",
        "",
        *([verdict, ""] if verdict else []),
        f"**Recommendation:** {recommendation(posture_key, run)}",
        "",
        "The Markdown reports and revision plan contain the full review; the local Review Desk is optional.",
        "",
        f"**Inventory:** {counted(len(substance), 'substantive comment')}, "
        f"{counted(len(writing), 'editing comment')}, and {counted(len(concerns), 'principal publication concern')}."
        if include_writing else
        f"**Inventory:** {counted(len(substance), 'substantive comment')} and "
        f"{counted(len(concerns), 'principal publication concern')}. {WRITING_NOT_CHECKED}",
        "",
        "## Recommended reading order",
        "",
        *reading_order,
    ]
    lines.extend(["", "## Highest-priority concerns", ""])
    if not concerns:
        lines.append(no_blocking_issue(set_aside_phrase(set_aside)))
    for index, concern in enumerate(concerns, start=1):
        context = f"synthesis.json.principal_concerns[{index - 1}]"
        if not isinstance(concern, dict):
            raise ValueError(f"{context} must be an object")
        title = required_text(concern, "title", context)
        required_text(concern, "rationale", context)
        string_list(concern, "finding_ids", context)
        lines.append(
            f"{index}. [{title}](report.md#{markdown_anchor(index, title)})"
        )
    if summary := repair_summary(ledger, synthesis):
        lines.extend(["", summary])
    other_major = (
        len(string_list(synthesis, "other_major_finding_ids", "synthesis.json"))
        + len(unlisted_major_rows(ledger, synthesis))
    )
    if other_major:
        lines.extend(["", f"The referee report also lists {counted(other_major, 'other major issue')}."])

    figures = required_text(boundary, "figures", "run.json.assessment_boundary")
    equations = required_text(boundary, "equations", "run.json.assessment_boundary")
    appendix = required_text(boundary, "appendix", "run.json.assessment_boundary")
    notes = optional_text(boundary, "notes", "run.json.assessment_boundary")
    replication = humanize(capabilities.get("replication_code"))
    lines.extend([
        "",
        "## What was reviewed",
        "",
        f"- **Materials:** {source_coverage(run)}; appendix {humanize(appendix)}.",
        f"- **Figures and equations:** figures {humanize(figures)}; equations {humanize(equations)}.",
    ])
    unchecked: list[str] = []
    if appendix in {"not_available", "not_supplied", "unavailable"}:
        unchecked.append("No appendix was available for review.")
    if capabilities.get("live_literature_search") is not True:
        unchecked.append("The review did not independently check the live literature.")
    if replication in {"not supplied", "not available", "not permitted"}:
        unchecked.append(f"Replication code was {replication}, so the reported results were not rerun.")
    elif replication == "static only":
        unchecked.append("Replication code was read but not executed.")
    if notes:
        unchecked.append(notes)
    if unchecked:
        lines.extend(["", "## What could not be checked", ""])
        lines.extend(f"- {value}" for value in unchecked)
    lines.extend([
        "",
        "## Review files",
        "",
        "| Purpose | Open |",
        "|---|---|",
    ])
    for title, group, path in author_documents(review_dir, include_writing):
        if path == "README.md":
            continue
        safe_title = title.replace("|", "\\|")
        lines.append(f"| {group}: {safe_title} | [{safe_title}]({path}) |")
    lines.extend([
        "",
        "## Carry work into the next round",
        "",
        "Use Review Desk to set your priority, add an instruction or response, and choose **Open**, **Ready for review**, or **Set aside** for each comment. Ready for review means either that a change was made or that a reasoned response is ready to assess. Set aside distinguishes comments to revisit next round from comments that do not apply or cannot be addressed. The exported revision brief carries these choices and your notes into the next round.",
    ])
    rendered = "\n".join(lines).rstrip() + "\n"
    assert_author_facing_markdown_safe(rendered, "README.md")
    return rendered


def _markdown_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def _sentence(value: Any) -> str:
    return with_full_stop(one_line(str(value or "")))


def _source_citation(source: dict[str, Any]) -> str:
    title = required_text(source, "title", f"external source {source.get('id')}")
    metadata = source.get("bibliographic_metadata")
    author_names: list[str] = []
    year = ""
    venue = ""
    doi = ""
    if isinstance(metadata, dict):
        raw_venue = metadata.get("venue")
        if isinstance(raw_venue, str) and raw_venue.strip():
            venue = " ".join(raw_venue.split())
        raw_identifiers = metadata.get("identifiers")
        if isinstance(raw_identifiers, list):
            doi = next(
                (
                    " ".join(str(row.get("value")).split())
                    for row in raw_identifiers
                    if isinstance(row, dict) and row.get("scheme") == "doi"
                    and isinstance(row.get("value"), str) and row.get("value").strip()
                ),
                "",
            )
        raw_authors = metadata.get("authors")
        if isinstance(raw_authors, list):
            author_names = [
                str(row.get("name")).strip()
                for row in raw_authors
                if isinstance(row, dict) and isinstance(row.get("name"), str) and row.get("name").strip()
            ]
        # The year belongs to the version whose venue and DOI follow it.
        raw_date = metadata.get("publication_date") or metadata.get("first_public_date")
        if isinstance(raw_date, str) and re.match(r"^[0-9]{4}", raw_date):
            year = raw_date[:4]
    if len(author_names) == 1:
        authors = author_names[0]
    elif len(author_names) == 2:
        authors = f"{author_names[0]} and {author_names[1]}"
    elif len(author_names) == 3:
        authors = f"{author_names[0]}, {author_names[1]}, and {author_names[2]}"
    elif author_names:
        authors = f"{author_names[0]} et al."
    else:
        authors = ""
    title_label = _markdown_label(title)
    raw_url = source.get("url")
    linked_title = f"[{title_label}](<{raw_url}>)" if isinstance(raw_url, str) and raw_url.startswith("https://") else title_label
    prefix = authors + (f" ({year})" if authors and year else "")
    citation = f"{prefix}, {linked_title}" if prefix else linked_title
    # Name the venue and DOI so a reader can check the comparator's standing.
    if venue:
        citation += f", {_markdown_label(venue)}"
    if doi:
        citation += f", doi:{_markdown_label(doi)}"
    return citation


MATERIAL_LITERATURE_RELATIONS = {
    "closest_antecedent", "material_overlap", "adjacent_contribution",
    "method_or_data_precedent", "contradictory_result", "replication",
}

AUTHOR_FACING_MATERIALITY_EFFECTS = {
    "changes_priority", "changes_credit", "narrows_contribution",
    "changes_interpretation",
}

AUTHOR_FACING_LITERATURE_DISPOSITIONS = {
    "closest", "material_prior_work", "material_adjacent",
}

# The author cannot follow a request to cite or compare a work that is not shown.
LITERATURE_REQUESTS = {"add_citation", "compare_directly"}

INTERNAL_LITERATURE_ID = re.compile(
    r"\b(?:EXT|WORK|QRYF?|ANC|CLM|SRC|LIT-(?:CMP|CLM|SCR|RND))-[0-9]{2,}\b", re.ASCII,
)

LITERATURE_RELATION_PRIORITY = {
    "closest_antecedent": 0,
    "material_overlap": 1,
    "contradictory_result": 2,
    "replication": 3,
    "method_or_data_precedent": 4,
    "adjacent_contribution": 5,
}

LITERATURE_ASSESSMENT_VERDICT = {
    "contradicted": "is not convincing as written.",
    "materially_overstated": "is materially overstated.",
    "positioning_incomplete": "",  # The assessment note names the work that is missing.
    "supported_if_narrowed": "is convincing only in a narrower form.",
    "bounded": "could not be judged from the sources available for this review.",
    "supported": "holds against the work found in this review.",
}


def manuscript_text(review_dir: Path) -> str:
    """Return the supplied paper as text, to tell its own sentences from a summary of them."""
    if not (review_dir / "evidence" / "source-manifest.json").is_file():
        return ""
    query = SourceQuery(review_dir)
    return "\n".join(
        query.authenticate(source_id)[0]
        for source_id, source in query.sources.items() if source.get("role") == "manuscript"
    )


def _is_verbatim(sentence: str, manuscript: str) -> bool:
    """Compare letters and digits only: a text layer breaks lines, words and quotation marks.

    The name of a TeX command, as in ``\\emph{first}``, is no word of the paper.
    """
    def plain(text: str) -> str:
        text = re.sub(r"\\[A-Za-z]+", "", text)
        return "".join(character for character in text.casefold() if character.isalnum())

    return bool(plain(sentence)) and plain(sentence) in plain(drop_pdf_markers(manuscript))


def _unique_sentences(values: list[Any]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        sentence = _sentence(value)
        key = " ".join(sentence.lower().split())
        if sentence and key not in seen:
            seen.add(key)
            output.append(sentence)
    return output


def _author_facing_sentence(value: Any, internal_ids: set[str], context: str) -> str:
    sentence = _sentence(value)
    leaked_ids = {
        internal_id for internal_id in sorted(internal_ids)
        if re.search(rf"\b{re.escape(internal_id)}\b", sentence, re.ASCII)
    }
    leaked_ids.update(INTERNAL_LITERATURE_ID.findall(sentence))
    if leaked_ids:
        raise ValueError(
            f"{context} must use reader-facing prose rather than internal identifiers: "
            + ", ".join(sorted(leaked_ids))
        )
    return sentence


def _literature_work_maps(
    audit: dict[str, Any],
    sources: dict[str, dict[str, Any]],
) -> tuple[dict[str, str], dict[str, str]]:
    raw_families = audit.get("work_families")
    if not isinstance(raw_families, list):
        raise ValueError("current external-sources.json must provide a work_families array")
    family_by_source: dict[str, str] = {}
    preferred_by_family: dict[str, str] = {}
    for index, family in enumerate(raw_families):
        if not isinstance(family, dict):
            raise ValueError(f"external-sources.json work family {index} must be an object")
        family_id = family.get("id")
        members = family.get("member_source_ids")
        if not isinstance(family_id, str) or not isinstance(members, list):
            raise ValueError(f"external-sources.json work family {index} is incomplete")
        for source_id in members:
            if isinstance(source_id, str):
                family_by_source[source_id] = family_id
        preferred = family.get("preferred_source_id")
        if isinstance(preferred, str) and preferred in sources:
            preferred_by_family[family_id] = preferred
    for source_id, source in sources.items():
        metadata = source.get("bibliographic_metadata")
        family_id = metadata.get("work_family_id") if isinstance(metadata, dict) else None
        if isinstance(family_id, str) and family_id:
            family_by_source.setdefault(source_id, family_id)
    return family_by_source, preferred_by_family


def _literature_group_key(source: dict[str, Any], family_id: str | None) -> str:
    if family_id:
        return f"work:{family_id}"
    stable_id = source.get("stable_id")
    if isinstance(stable_id, str) and stable_id.strip():
        return "stable:" + stable_id.strip().lower()
    return f"source:{source.get('id')}"


def reported_results(source: dict[str, Any], internal_ids: set[str]) -> tuple[str, bool]:
    """Say what a source reports as its main result, and whether only its abstract was read."""
    records = [
        record for record in source.get("support_records") or []
        if isinstance(record, dict) and record.get("proposition_kind") == "reported_main_result"
        and record.get("support_state") == "supported"
    ]
    abstract_only = all(record.get("access_scope") == "abstract" for record in records)
    results = []
    for record in records:
        result = _author_facing_sentence(
            record.get("proposition"), internal_ids, f"external source {source.get('id')} reported result",
        )
        results.append(f"“{result}”" if record.get("proposition") == record.get("snapshot_excerpt") else result)
    if not results:
        return "", False
    return f"The {'abstract' if abstract_only else 'source'} reports: {' '.join(results)}", abstract_only


def open_literature_lines(
    screenings: list[Any],
    sources: dict[str, dict[str, Any]],
    family_by_source: dict[str, str],
    preferred_by_family: dict[str, str],
    shown: set[str],
    internal_ids: set[str],
) -> list[str]:
    """Name the works whose bearing on the paper this review could not settle.

    A result that the review has recorded is printed with its work, so that the
    author does not have to look for it.
    """
    from_abstract: dict[str, str] = {}
    unread: dict[str, str] = {}
    unsettled: dict[str, str] = {}
    for screening in screenings:
        if not isinstance(screening, dict) or "unresolved" not in {
            screening.get("materiality"), screening.get("disposition"),
        }:
            continue
        source = sources.get(screening.get("source_id"))
        if source is None:
            continue
        family_id = family_by_source.get(str(source.get("id")))
        key = _literature_group_key(source, family_id)
        if key in shown:
            continue
        citation = _source_citation(sources.get(preferred_by_family.get(family_id or "")) or source)
        result, abstract_only = reported_results(source, internal_ids)
        group = (
            unsettled if screening.get("screening_scope") == "full_text"
            else from_abstract if abstract_only else unread
        )
        group.setdefault(key, f"{citation}. {result}" if result else citation)
    lines: list[str] = []
    for lead, works in (
        (
            "The following results are known from the abstract only. Please compare them with yours:",
            list(from_abstract.values()),
        ),
        (
            "Please check how the following works relate to this paper, because their full text "
            "could not be read for this review:",
            [work for key, work in unread.items() if key not in from_abstract],
        ),
        (
            "This review could not settle how the following works relate to this paper, so "
            "please check them:",
            [work for key, work in unsettled.items() if key not in from_abstract and key not in unread],
        ),
    ):
        if works and lines:
            lines.append("")
        if len(works) > 2 or any(" reports: " in work for work in works):
            lines.extend([lead, "", *(f"- {work}" for work in works)])
        elif works:
            lines.append(f"{lead} {'; '.join(works)}.")
    return lines


def contribution_comparison_lines(
    external_sources: dict[str, Any] | None, *, material_only: bool = False, manuscript: str = "",
) -> list[str]:
    """Project verified literature evidence into one author-facing synthesis.

    Search confidentiality governs outbound queries; it does not require the
    final report to conceal public papers whose metadata and propositions have
    been verified. Claim-specific rows remain separate in canonical evidence,
    while this projection cites each intellectual work once. Inconclusive or
    background rows remain in supporting evidence rather than being promoted
    into affirmative author-facing claims.

    Three kinds of result are never left there. A study that contradicts a
    claim, or that the author is asked to cite or compare, is shown even when it
    is only adjacent or only its abstract could be read, and works that could
    not be read are named so that the author can check them. ``material_only``
    gives the narrower projection of releases before 0.4.0. A claim that is a
    sentence of ``manuscript`` is printed as a quotation.
    """
    if not isinstance(external_sources, dict) or external_sources.get("schema_version") != "0.4":
        return []
    audit = external_sources.get("frontier_audit")
    if not isinstance(audit, dict):
        return []
    raw_sources = external_sources.get("sources")
    raw_comparisons = audit.get("literature_comparisons")
    raw_claims = audit.get("claim_assessments")
    raw_screenings = audit.get("candidate_screening")
    if not all(isinstance(value, list) for value in (
        raw_sources, raw_comparisons, raw_claims, raw_screenings,
    )):
        raise ValueError(
            "current external-sources.json must provide sources, claim_assessments, "
            "literature_comparisons, and candidate_screening arrays"
        )
    by_id = {
        row.get("id"): row
        for row in raw_sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    internal_ids = {
        row.get("id")
        for collection in (raw_sources, raw_comparisons, raw_claims, raw_screenings)
        for row in collection
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    family_by_source, preferred_by_family = _literature_work_maps(audit, by_id)

    # A supported comparison is evidence, not by itself an author-facing
    # criticism.  Its owning source-claim screening must also conclude that the
    # work materially changes priority, credit, contribution, or
    # interpretation, or ask the author to cite or compare it.  This join keeps
    # other adjacent/background comparisons in the audit trail without promoting
    # them into the referee report.
    contradicting_ids = {
        row.get("id") for row in raw_comparisons
        if isinstance(row, dict) and row.get("relation_type") == "contradictory_result"
        and isinstance(row.get("id"), str)
    }
    eligible_comparison_ids: set[str] = set()
    requested_ids: set[str] = set()
    for index, screening in enumerate(raw_screenings):
        if not isinstance(screening, dict):
            raise ValueError(f"external-sources.json candidate screening {index} must be an object")
        comparison_ids = screening.get("comparison_ids")
        if not isinstance(comparison_ids, list):
            raise ValueError(
                f"external-sources.json candidate screening {screening.get('id')} "
                "must provide comparison_ids"
            )
        if (
            screening.get("materiality") == "material"
            and screening.get("materiality_effect") in AUTHOR_FACING_MATERIALITY_EFFECTS
            and screening.get("disposition") in AUTHOR_FACING_LITERATURE_DISPOSITIONS
        ):
            eligible_comparison_ids.update(
                comparison_id
                for comparison_id in comparison_ids
                if isinstance(comparison_id, str)
            )
        elif not material_only and screening.get("disposition") not in {"excluded", "version_duplicate"}:
            eligible_comparison_ids.update(contradicting_ids.intersection(comparison_ids))
            if LITERATURE_REQUESTS.intersection(screening.get("recommended_actions") or []):
                requested_ids.update(comparison_ids)

    grouped: dict[str, dict[str, Any]] = {}
    linked_claim_ids: list[str] = []
    for index, comparison in enumerate(raw_comparisons):
        if not isinstance(comparison, dict):
            raise ValueError(f"external-sources.json literature comparison {index} must be an object")
        if comparison.get("assessment_state") != "supported" or not (
            comparison.get("id") in requested_ids
            or comparison.get("id") in eligible_comparison_ids
            and comparison.get("relation_type") in MATERIAL_LITERATURE_RELATIONS
        ):
            continue
        source_id = comparison.get("source_id")
        source = by_id.get(source_id)
        if source is None:
            raise ValueError(f"external-sources.json comparison references unknown source {source_id}")
        comparison_sentences = [
            _author_facing_sentence(
                comparison.get(field),
                internal_ids,
                f"external-sources.json comparison {comparison.get('id')}.{field}",
            )
            for field in ("source_contribution", "overlap", "surviving_difference")
        ]
        if not all(comparison_sentences):
            raise ValueError(f"external-sources.json comparison {comparison.get('id')} is incomplete")
        claim_id = comparison.get("claim_id")
        if isinstance(claim_id, str) and claim_id not in linked_claim_ids:
            linked_claim_ids.append(claim_id)
        family_id = family_by_source.get(str(source_id))
        key = _literature_group_key(source, family_id)
        group = grouped.setdefault(key, {
            "family_id": family_id,
            "source_ids": [],
            "comparisons": [],
        })
        if source_id not in group["source_ids"]:
            group["source_ids"].append(source_id)
        group["comparisons"].append((index, comparison))

    open_lines = [] if material_only else open_literature_lines(
        raw_screenings, by_id, family_by_source, preferred_by_family, set(grouped), internal_ids,
    )
    if not grouped:
        return open_lines

    claim_by_id: dict[str, dict[str, Any]] = {}
    for index, claim in enumerate(raw_claims):
        if not isinstance(claim, dict):
            raise ValueError(f"external-sources.json claim assessment {index} must be an object")
        claim_id = claim.get("id")
        if isinstance(claim_id, str):
            claim_by_id[claim_id] = claim
    missing_claims = [claim_id for claim_id in linked_claim_ids if claim_id not in claim_by_id]
    if missing_claims:
        raise ValueError(
            "material literature comparisons lack claim assessments: "
            + ", ".join(missing_claims)
        )

    linked_claims = [claim_by_id[claim_id] for claim_id in linked_claim_ids]
    source_lines: list[str] = []

    # Each suggested change follows the study that it concerns.
    changes_printed: set[str] = set()

    def suggested_changes(comparison_ids: set[Any]) -> list[str]:
        changes: list[str] = []
        for screening in raw_screenings:
            if not comparison_ids.intersection(screening["comparison_ids"]):
                continue
            change = _author_facing_sentence(
                screening.get("recommended_change"),
                internal_ids,
                f"external-sources.json candidate screening {screening.get('id')}.recommended_change",
            )
            if change and change.lower() not in changes_printed:
                changes_printed.add(change.lower())
                changes.append(change)
        return changes

    ordered_groups = sorted(
        grouped.values(),
        key=lambda group: min(
            (
                LITERATURE_RELATION_PRIORITY.get(row.get("relation_type"), 99),
                index,
            )
            for index, row in group["comparisons"]
        ),
    )
    for group in ordered_groups:
        comparisons = sorted(
            group["comparisons"],
            key=lambda item: (
                LITERATURE_RELATION_PRIORITY.get(item[1].get("relation_type"), 99),
                item[0],
            ),
        )
        family_id = group["family_id"]
        preferred_id = preferred_by_family.get(family_id) if family_id else None
        citation_source = by_id.get(preferred_id) or by_id[group["source_ids"][0]]
        # What the two papers share stays in the evidence: printed under every
        # study, "Both papers ..." became a refrain.
        scopes = {
            screening.get("screening_scope") for screening in raw_screenings
            if screening.get("source_id") in group["source_ids"]
        }
        abstract_only = "abstract" in scopes and "full_text" not in scopes
        sentences = _unique_sentences([
            *(row.get("source_contribution") for _, row in comparisons),
            *(["Only the abstract of this study could be read."] if abstract_only else []),
            *(row.get("surviving_difference") for _, row in comparisons),
        ])
        source_lines.extend([f"**{_source_citation(citation_source)}.** {' '.join(sentences)}", ""])
        if changes := suggested_changes({row.get("id") for _, row in comparisons}):
            source_lines.extend([f"**Suggested revision:** {' '.join(changes)}", ""])

    claim_lines: list[str] = []
    for claim_number, claim in enumerate(linked_claims, start=1):
        assessment = claim.get("assessment")
        verdict = LITERATURE_ASSESSMENT_VERDICT.get(assessment)
        claim_text = _author_facing_sentence(
            claim.get("claim_text"),
            internal_ids,
            f"external-sources.json claim assessment {claim.get('id')}.claim_text",
        )
        note = _author_facing_sentence(
            claim.get("assessment_note"),
            internal_ids,
            f"external-sources.json claim assessment {claim.get('id')}.assessment_note",
        )
        restatement = _author_facing_sentence(
            claim.get("fair_restatement"),
            internal_ids,
            f"external-sources.json claim assessment {claim.get('id')}.fair_restatement",
        )
        if verdict is None or not all((claim_text, note, restatement)):
            raise ValueError(f"external-sources.json claim assessment {claim.get('id')} is incomplete")
        line = f"“{claim_text}”" if _is_verbatim(claim_text, manuscript) else claim_text
        if len(linked_claims) > 1:
            line = f"{claim_number}. {line}"
        elif line != claim_text:
            line = f"The paper claims: {line}"
        elif not re.match(r"The (?:paper|manuscript|authors?)\b", line):
            line = f"The paper claims, in short: {line}"
        line = " ".join(part for part in (line, f"That claim {verdict}" if verdict else "", note) if part)
        if assessment != "supported":
            line += f" A more defensible formulation is: “{restatement}”"
        claim_lines.append(line)
    lines = [*claim_lines, ""]
    if len(claim_lines) > 1:
        lines = ["The literature bears on these claims of the paper:", "", *lines]
    lines.extend(source_lines)

    while lines and not lines[-1]:
        lines.pop()
    if not open_lines and not material_only and audit.get("status") == "bounded":
        open_lines = ["The search for related work was limited, so a closer study may exist."]
    if open_lines:
        lines.extend(["", *open_lines] if lines[-1] else open_lines)
    return lines


def other_works_cited(
    external_sources: dict[str, Any] | None, comments: list[dict[str, Any]], literature: list[str],
) -> list[str]:
    """Reference each work that a comment uses as evidence and the *literature* section does not list."""
    audit = external_sources.get("frontier_audit") if isinstance(external_sources, dict) else None
    if not isinstance(audit, dict) or external_sources.get("schema_version") != "0.4":
        return []
    sources = {
        row["id"]: row for row in external_sources.get("sources") or []
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    family_by_source, preferred_by_family = _literature_work_maps(audit, sources)
    listed = "\n".join(literature)
    citations: dict[str, str] = {}
    for evidence in (row for comment in comments for row in comment.get("evidence") or []):
        source = sources.get(evidence.get("source_record_id"))
        if source is None:
            continue
        family_id = family_by_source.get(source["id"])
        versions = [row for row in sources.values() if family_id and family_by_source.get(row["id"]) == family_id]
        if not any(_source_citation(row) in listed for row in versions or [source]):
            citations[_literature_group_key(source, family_id)] = _source_citation(
                sources.get(preferred_by_family.get(family_id or "")) or source
            )
    return [f"- {citation}." for citation in citations.values()]


def render_report(
    ledger: dict[str, Any],
    synthesis: dict[str, Any],
    include_writing: bool = True,
    round_reconciliation: dict[str, Any] | None = None,
    external_sources: dict[str, Any] | None = None,
    run: dict[str, Any] | None = None,
    manuscript: str = "",
    set_aside: Iterable[dict[str, Any]] = (),
) -> str:
    all_rows = finding_rows(ledger)
    by_id: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(all_rows):
        finding_id = required_text(row, "id", f"findings.json.findings[{index}]")
        if finding_id in by_id:
            raise ValueError(f"findings.json contains duplicate finding id {finding_id}")
        by_id[finding_id] = row
    substance = active_rows(ledger, "substance")
    overall_assessment = required_text(synthesis, "overall_assessment", "synthesis.json")
    posture_key = required_text(synthesis, "review_posture", "synthesis.json")
    if posture_key not in POSTURE:
        raise ValueError(f"synthesis.json.review_posture has unsupported value {posture_key!r}")
    posture_rationale = required_text(synthesis, "posture_rationale", "synthesis.json")
    convincingness = required_text(synthesis, "convincingness", "synthesis.json")
    strengths = string_list(synthesis, "strengths", "synthesis.json")
    quick = run is not None and run.get("mode") == "quick"
    upgrade_conditions = string_list(synthesis, "upgrade_conditions", "synthesis.json")
    lines = [
        "# Referee Report",
        "",
        review_navigation(include_writing),
        "",
        *([QUICK_REVIEW + ("" if include_writing else " It did not check the writing."), ""] if quick else []),
        "## Overall assessment",
        "",
        overall_assessment,
    ]
    if strengths:
        lines.extend(["", "The main strengths worth preserving are:", ""])
        lines.extend(f"- {value}" for value in strengths)
    comparison_lines = contribution_comparison_lines(external_sources, manuscript=manuscript)
    if round_reconciliation is not None:
        records = round_reconciliation.get("records")
        new_finding_ids = round_reconciliation.get("new_finding_ids")
        if not isinstance(records, list) or not isinstance(new_finding_ids, list):
            raise ValueError(
                "evidence/round-reconciliation.json must provide records and new_finding_ids arrays"
            )
        outcomes = [
            row.get("outcome")
            for row in records
            if isinstance(row, dict)
        ]
        if len(outcomes) != len(records):
            raise ValueError(
                "evidence/round-reconciliation.json.records must contain objects"
            )
        allowed_outcomes = {
            "resolved", "partly_resolved", "unchanged", "superseded", "user_excluded",
        }
        unsupported = sorted(
            {value for value in outcomes if value not in allowed_outcomes},
            key=str,
        )
        if unsupported:
            raise ValueError(
                "evidence/round-reconciliation.json has unsupported outcomes: "
                + ", ".join(str(value) for value in unsupported)
            )
        resolved = outcomes.count("resolved")
        remaining = sum(
            value in {"partly_resolved", "unchanged", "superseded"}
            for value in outcomes
        )
        excluded = outcomes.count("user_excluded")
        earlier = sum(
            row.get("outcome") == "user_excluded" for row in round_reconciliation.get("closed_findings") or []
        )
        lines.extend([
            "",
            "## Progress since the prior review",
            "",
            f"The independent recheck finds {counted(resolved, 'prior comment')} resolved, "
            f"{counted(remaining, 'prior comment')} still active, and "
            f"{counted(excluded, 'prior comment')} set aside by the author"
            f"{f' in this round and {earlier} in earlier rounds' if earlier else ''}. "
            f"The fresh review pass identifies {counted(len(new_finding_ids), 'new issue')}. "
            "See [What changed since the prior review](evidence/round-reconciliation.md) "
            "for the finding-by-finding evidence.",
        ])
    lines.extend([
        "",
        "## Recommendation and main grounds",
        "",
        *(
            [" ".join(technical_verdict(ledger, synthesis, set_aside)).strip(), ""]
            if posture_key == "not_assessed" else []
        ),
        f"**Recommendation**: {recommendation(posture_key, run)}",
        "",
        posture_rationale,
    ])
    if ground := set_aside_ground(synthesis, set_aside):
        lines.extend(["", ground])
    if upgrade_conditions:
        lines.extend(["", "The assessment would improve with these revisions:", ""])
        lines.extend(f"- {value}" for value in upgrade_conditions)
    numbers = comment_numbers(ledger)
    if first := order_of_work(ledger, synthesis):
        lines.extend([
            "", f"Before you reword a number or a claim, settle {first}, because that work can change the results.",
        ])
    lines.extend(["", "## Issues that could prevent publication", ""])
    concerns = synthesis.get("principal_concerns")
    if not isinstance(concerns, list):
        raise ValueError("synthesis.json.principal_concerns must be an array")
    left_out = set_aside_phrase(set_aside)
    if not concerns:
        lines.extend([no_blocking_issue(left_out), ""])
    else:
        if summary := repair_summary(ledger, synthesis):
            lines.extend([summary, ""])
        if left_out and posture_key != "not_assessed":  # The verdict has said it.
            lines.extend([f"This section leaves out {left_out}.", ""])
    for index, concern in enumerate(concerns, start=1):
        context = f"synthesis.json.principal_concerns[{index - 1}]"
        if not isinstance(concern, dict):
            raise ValueError(f"{context} must be an object")
        concern_id = required_text(concern, "id", context)
        concern_title = required_text(concern, "title", context)
        rationale = required_text(concern, "rationale", context)
        finding_ids = string_list(concern, "finding_ids", context)
        for finding_id in finding_ids:
            if finding_id not in by_id:
                raise ValueError(f"{context}.finding_ids references unknown finding {finding_id}")
        upgrade_condition = required_text(concern, "upgrade_condition", context)
        closing = [_sentence(upgrade_condition)]
        if linked := [numbers[finding_id] for finding_id in finding_ids if finding_id in numbers]:
            closing.append(f"See {comment_list(linked)}.")
        lines.extend([
            f"### {index}. {concern_title}",
            f"<!-- principal_concern_id: {concern_id} -->",
            f"<!-- linked_finding_ids: {', '.join(finding_ids)} -->",
            "",
            rationale,
            "",
            " ".join(closing),
            "",
        ])
    lines.extend(["## Other major issues", ""])
    other_rows: list[dict[str, Any]] = []
    for finding_id in string_list(synthesis, "other_major_finding_ids", "synthesis.json"):
        if finding_id not in by_id:
            raise ValueError(f"synthesis.json.other_major_finding_ids references unknown finding {finding_id}")
        other_rows.append(by_id[finding_id])
    unlisted = unlisted_major_rows(ledger, synthesis)

    def issue_line(row: dict[str, Any]) -> str:
        context = finding_context(row)
        title = optional_text(row, "title", context) or required_text(row, "issue", context)
        number = numbers.get(str(row.get("id")))
        return f"- **Comment {number}:** {_sentence(title)}" if number else f"- {_sentence(title)}"

    if other_rows:
        lines.extend(issue_line(row) for row in other_rows)
    else:
        lines.append("No other issue is likely to change the overall assessment.")
    if unlisted:
        lines.extend([
            "",
            "These major comments also need a response, but none is likely to change the assessment by itself:"
            if other_rows else "These major comments still need a response:",
            "",
            *(issue_line(row) for row in unlisted),
        ])
    # The same hidden marker the principal concerns use: the validator reads
    # the IDs from it and Review Desk turns it into jump buttons. One marker
    # after the lists keeps the bullets a single list in the PDF.
    if listed := [str(row.get("id")) for row in other_rows + unlisted]:
        lines.extend(["", f"<!-- linked_finding_ids: {', '.join(listed)} -->"])
    lines.extend([
        "",
        "## Is the argument convincing?",
        "",
        convincingness,
    ])
    if comparison_lines:
        lines.extend([
            "",
            "## Closest literature and key differences",
            "",
            *comparison_lines,
        ])
    lines.extend([
        "",
        f"## Detailed Comments ({len(substance)})",
        "",
    ])
    lines.append(
        "\n\n".join(detail_block(index, row) for index, row in enumerate(substance, start=1))
        or "There are no open comments on the substance of the paper."
    )
    if works := other_works_cited(
        external_sources, substance + active_rows(ledger, "writing"), comparison_lines,
    ):
        lines.extend(["", "## Other works cited", "", *works])
    rendered = "\n".join(lines).rstrip() + "\n"
    assert_author_facing_markdown_safe(rendered, "report.md")
    return rendered


def markdown_cell(value: Any) -> str:
    """Render one structured value safely inside a Markdown table cell."""
    return " ".join(str(value or "—").split()).replace("|", r"\|")


def related_comments(row: dict[str, Any], ledger: dict[str, Any], context: str) -> str:
    """Name the comments that a writing-audit row links, by their report numbers.

    A row can link comments of both reports: "Comments 2 and 7; editing comment 3".
    """
    ids = row.get("finding_ids", [])
    if not isinstance(ids, list):
        raise ValueError(f"{context}.finding_ids must be an array")
    substance, writing = (comment_numbers(ledger, channel) for channel in ("substance", "writing"))
    if unknown := [str(value) for value in ids if value not in substance and value not in writing]:
        raise ValueError(
            f"{context}.finding_ids names {', '.join(unknown)}, which is no active finding in findings.json"
        )
    return "; ".join(
        numbered(noun, found)
        for noun, numbers in (("Comment", substance), ("editing comment", writing))
        if (found := [numbers[value] for value in ids if value in numbers])
    )


def related_comments_cell(row: dict[str, Any], ledger: dict[str, Any], context: str) -> str:
    text = related_comments(row, ledger, context)
    return text[:1].upper() + text[1:] or "—"


# Plain headings for the kinds of correction in evidence/writing.json.
MECHANICS_LABELS = {
    "article_usage": "Articles",
    "spelling_typo": "Spelling",
    "preposition_idiom": "Prepositions and idiom",
    "tense_voice": "Tense and voice",
    "pronoun_antecedent": "Pronouns",
    "cross_reference": "Cross-references",
    "other": "Further corrections",
}
# A note about how the reviewer checked a passage, such as "Confirmed on the page
# image", tells the author nothing. A note that also says what to do is kept.
_PROCESS_NOTE = re.compile(
    r"^(?:confirmed|verified|checked)(?: (?:on|in|against|from) the [\w -]{1,40})?[.!]?$"
    r"|\b(?:confirmed|verified|checked|visible|seen)\b[^,;:]*"
    r"\b(?:page image|text layer|(?:rendered|extracted) \w+)[.!]?$",
    re.IGNORECASE,
)


def mechanics_label(kind: Any) -> str:
    return MECHANICS_LABELS.get(str(kind)) or humanize(kind).capitalize()


def render_current_writing_report(
    ledger: dict[str, Any],
    writing_audit: dict[str, Any],
    run: dict[str, Any],
) -> str:
    """Project the current editing comments entirely from canonical JSON state."""
    if writing_audit.get("schema_version") != "0.4":
        raise ValueError("canonical editing-comments generation requires writing audit schema_version 0.4")
    if writing_audit.get("review_id") != ledger.get("review_id") or run.get("review_id") != ledger.get("review_id"):
        raise ValueError("run, findings, and writing audit review_id values must match")

    requested_addons = (
        []
        if "requested_addons" not in run
        and not (run.get("schema_version") == "0.4" and run.get("mode") == "full")
        else string_list(run, "requested_addons", "run.json")
    )
    unknown_addons = sorted(set(requested_addons) - {"journal_fit"})
    if unknown_addons:
        raise ValueError("run.json.requested_addons contains unsupported values: " + ", ".join(unknown_addons))
    journal_requested = "journal_fit" in requested_addons

    venue = writing_audit.get("venue_fit")
    if not isinstance(venue, dict):
        raise ValueError("evidence/writing.json.venue_fit must be an object")
    venue_status = venue.get("status")
    venue_candidates = validate_current_venue_fit(venue, journal_requested)

    writing_rows = active_rows(ledger, "writing")
    writing_by_id = {
        row["id"]: row
        for row in writing_rows
        if isinstance(row.get("id"), str)
    }
    highest_ids = string_list(
        writing_audit,
        "highest_return_finding_ids",
        "evidence/writing.json",
    )

    lines = [
        "# Editing comments",
        "",
        review_navigation(include_writing=True),
        "",
        "## Editing assessment",
        "",
        required_text(writing_audit, "assessment_summary", "evidence/writing.json"),
        "",
        f"**Paper-specific lens:** {required_text(writing_audit, 'paper_type_lens', 'evidence/writing.json')}",
        "",
        "**Strengths to preserve**",
        "",
    ]
    strengths = string_list(writing_audit, "strengths", "evidence/writing.json")
    lines.extend(f"- {strength}" for strength in strengths)

    lines.extend(["", "## Highest-return editing revisions", ""])
    if highest_ids:
        for index, finding_id in enumerate(highest_ids, start=1):
            row = writing_by_id.get(finding_id)
            if row is None:
                raise ValueError(
                    f"evidence/writing.json highest-return ID {finding_id} is not an active writing finding"
                )
            context = finding_context(row)
            title = optional_text(row, "title", context) or required_text(row, "issue", context)
            lines.append(f"{index}. **{_sentence(title)}** {constructive_feedback(row)}")
    else:
        lines.append("No active editing finding currently requires a prioritized revision.")

    section_rows = writing_audit.get("section_audit")
    if not isinstance(section_rows, list):
        raise ValueError("evidence/writing.json.section_audit must be an array")
    lines.extend([
        "",
        "## Section-by-section reader audit",
        "",
        "| Section | Current job | What works | Reader friction | Revision direction | Related comments |",
        "|---|---|---|---|---|---|",
    ])
    for index, row in enumerate(section_rows):
        if not isinstance(row, dict):
            raise ValueError(f"evidence/writing.json.section_audit[{index}] must be an object")
        section = reader_facing_locator(
            required_text(row, "section", f"evidence/writing.json.section_audit[{index}]"),
            f"evidence/writing.json.section_audit[{index}].section",
        )
        lines.append(
            "| "
            + " | ".join([
                markdown_cell(section),
                markdown_cell(row.get("current_job")),
                markdown_cell(row.get("what_works")),
                markdown_cell(row.get("reader_friction")),
                markdown_cell(row.get("revision_direction")),
                related_comments_cell(row, ledger, f"evidence/writing.json.section_audit[{index}]"),
            ])
            + " |"
        )

    consistency_rows = writing_audit.get("consistency_groups")
    if not isinstance(consistency_rows, list):
        raise ValueError("evidence/writing.json.consistency_groups must be an array")
    lines.extend([
        "",
        "## Terminology, definitions, and notation",
        "",
        required_text(writing_audit, "terminology_summary", "evidence/writing.json"),
    ])
    consistent: list[str] = []
    to_change: list[str] = []
    for index, row in enumerate(consistency_rows):
        if not isinstance(row, dict):
            raise ValueError(f"evidence/writing.json.consistency_groups[{index}] must be an object")
        variants = row.get("variants")
        if not isinstance(variants, list):
            raise ValueError(f"evidence/writing.json.consistency_groups[{index}].variants must be an array")
        locations_checked = reader_facing_locator(
            required_text(
                row,
                "locations_checked",
                f"evidence/writing.json.consistency_groups[{index}]",
            ),
            f"evidence/writing.json.consistency_groups[{index}].locations_checked",
        )
        if row.get("status") == "consistent" and not row.get("finding_ids"):
            consistent.append(" ".join(str(row.get("object")).split()))
            continue
        to_change.append(
            "| "
            + " | ".join([
                markdown_cell(row.get("object")),
                markdown_cell(humanize(row.get("status"))),
                markdown_cell(row.get("preferred")),
                markdown_cell("; ".join(str(value) for value in variants)),
                markdown_cell(locations_checked),
                related_comments_cell(row, ledger, f"evidence/writing.json.consistency_groups[{index}]"),
            ])
            + " |"
        )
    if to_change:
        lines.extend([
            "",
            "| Object | Status | Preferred form | Variants checked | Locations checked | Related comments |",
            "|---|---|---|---|---|---|",
            *to_change,
        ])
    if consistent:
        lines.extend(["", f"Checked and used consistently: {'; '.join(consistent)}."])

    lines.extend([
        "",
        "## Tables and figures as writing",
        "",
        required_text(writing_audit, "exhibit_summary", "evidence/writing.json"),
        "",
        "## Mechanics and copyedit inventory",
        "",
    ])
    mechanics_rows = writing_audit.get("mechanics")
    if not isinstance(mechanics_rows, list):
        raise ValueError("evidence/writing.json.mechanics must be an array")
    # One heading for each kind of correction. A kind without one is left out.
    printed: dict[str, list[str]] = {}
    for index, row in enumerate(mechanics_rows):
        context = f"evidence/writing.json.mechanics[{index}]"
        if not isinstance(row, dict):
            raise ValueError(f"{context} must be an object")
        occurrences = row.get("occurrences")
        if not isinstance(occurrences, list):
            raise ValueError(f"{context}.occurrences must be an array")
        group_id = required_text(row, "id", context)
        consequence = required_text(row, "reader_consequence", context)
        notes = required_text(row, "notes", context)
        bounded = row.get("status") == "bounded"
        if not occurrences and not bounded:
            continue
        group = printed.setdefault(mechanics_label(row.get("kind")), [])
        group.extend([
            f"<!-- writing_group_id: {group_id}; render_verification: {row.get('render_verification')} -->",
            "",
        ])
        for occurrence_index, occurrence in enumerate(occurrences):
            occurrence_context = f"{context}.occurrences[{occurrence_index}]"
            if not isinstance(occurrence, dict):
                raise ValueError(f"{occurrence_context} must be an object")
            display_locator = reader_facing_locator(
                required_text(occurrence, "locator", occurrence_context),
                occurrence_context,
                occurrence.get("reader_locator"),
            )
            before = required_text(occurrence, "quote", occurrence_context)
            after = required_text(occurrence, "correction", occurrence_context)
            group.extend([
                f"<!-- occurrence_source: {occurrence.get('source_provenance')}; render_verification: {occurrence.get('render_verification')} -->",
                f"- **{display_locator}:** Replace “{clean_join(before)}” with “{clean_join(after)}”",
            ])
        if occurrences:
            group.append("")
        if bounded:
            group.extend([f"This category could not be fully checked. {_sentence(notes)}", ""])
        else:
            notes = " ".join(
                sentence for sentence in split_sentences(notes) if not _PROCESS_NOTE.search(sentence)
            )
        if see_also := related_comments(row, ledger, context):
            # The comment explains the correction, so it is not explained here too.
            group.extend([f"See {see_also}.", ""])
        elif occurrences:
            group.extend([f"**Why it matters:** {consequence}", ""])
        if notes and not bounded:
            group.extend([notes, ""])
    # "Further corrections" follow the named kinds.
    if (further := printed.pop(MECHANICS_LABELS["other"], None)) is not None:
        printed[MECHANICS_LABELS["other"] if printed else "Corrections"] = further
    for number, (label, group) in enumerate(printed.items(), start=1):
        lines.extend([f"### {number}. {label}", *group])
    if not printed:
        start = "Apart from corrections that the author set aside, no" if writing_audit.get("corrections_set_aside") else "No"
        lines.extend([f"{start} correction to grammar, spelling, punctuation or cross-references is needed.", ""])

    style_rows = writing_audit.get("style_suggestions")
    if not isinstance(style_rows, list):
        raise ValueError("evidence/writing.json.style_suggestions must be an array")
    redundancy_rows = writing_audit.get("redundancy_map")
    if not isinstance(redundancy_rows, list):
        raise ValueError("evidence/writing.json.redundancy_map must be an array")
    lines.extend(["## Style and writing improvements", ""])
    if style_rows:
        lines.extend([
            "| Location | Current friction | Suggested revision | Priority | Related comments |",
            "|---|---|---|---|---|",
        ])
        for index, row in enumerate(style_rows):
            if not isinstance(row, dict):
                raise ValueError(f"evidence/writing.json.style_suggestions[{index}] must be an object")
            display_locator = reader_facing_locator(
                required_text(row, "locator", f"evidence/writing.json.style_suggestions[{index}]"),
                f"evidence/writing.json.style_suggestions[{index}].locator",
            )
            lines.append(
                "| "
                + " | ".join([
                    markdown_cell(display_locator),
                    markdown_cell(row.get("current_problem")),
                    markdown_cell(row.get("suggested_revision")),
                    markdown_cell(humanize(row.get("priority"))),
                    related_comments_cell(row, ledger, f"evidence/writing.json.style_suggestions[{index}]"),
                ])
                + " |"
            )
    else:
        lines.append("No additional style revision is recommended beyond the prioritized items above.")
    lines.extend(["", "### Redundancy and repetition", ""])
    if redundancy_rows:
        lines.extend([
            "| Repeated idea | Locations | Recommended home | Related comments |",
            "|---|---|---|---|",
        ])
        for index, row in enumerate(redundancy_rows):
            if not isinstance(row, dict):
                raise ValueError(f"evidence/writing.json.redundancy_map[{index}] must be an object")
            locations = row.get("locations")
            if not isinstance(locations, list):
                raise ValueError(f"evidence/writing.json.redundancy_map[{index}].locations must be an array")
            display_locations = [
                reader_facing_locator(
                    value,
                    f"evidence/writing.json.redundancy_map[{index}].locations[{location_index}]",
                )
                for location_index, value in enumerate(locations)
            ]
            lines.append(
                "| "
                + " | ".join([
                    markdown_cell(row.get("idea")),
                    markdown_cell("; ".join(display_locations)),
                    markdown_cell(row.get("recommended_home")),
                    related_comments_cell(row, ledger, f"evidence/writing.json.redundancy_map[{index}]"),
                ])
                + " |"
            )
    else:
        lines.append("No costly repetition or conflicting duplicate framing was identified.")

    if journal_requested:
        candidates = venue_candidates
        lines.extend([
            "",
            "## Journal fit and submission strategy",
            "",
            f"**Assessment status:** {humanize(venue_status)}"
            + (f" (evidence checked {venue.get('as_of_date')})" if venue.get("as_of_date") else ""),
            "",
            f"**Current contribution bar:** {required_text(venue, 'current_contribution_bar', 'evidence/writing.json.venue_fit')}",
            "",
            f"**Revision-contingent bar:** {required_text(venue, 'revision_contingent_bar', 'evidence/writing.json.venue_fit')}",
            "",
            f"**Recommended sequence:** {required_text(venue, 'recommended_strategy', 'evidence/writing.json.venue_fit')}",
            "",
            f"**Related comments:** {related_comments_cell(venue, ledger, 'evidence/writing.json.venue_fit')}",
        ])
        for index, candidate in enumerate(candidates, start=1):
            if not isinstance(candidate, dict):
                raise ValueError(f"evidence/writing.json.venue_fit.candidates[{index - 1}] must be an object")
            comparator_urls = candidate.get("recent_comparator_urls")
            if not isinstance(comparator_urls, list):
                raise ValueError(
                    f"evidence/writing.json.venue_fit.candidates[{index - 1}].recent_comparator_urls must be an array"
                )
            comparator_links = ", ".join(
                f"[comparator {position}]({url})"
                for position, url in enumerate(comparator_urls, start=1)
            )
            lines.extend([
                "",
                f"### {index}. {required_text(candidate, 'journal', f'evidence/writing.json.venue_fit.candidates[{index - 1}]')}",
                "",
                f"**Fit category:** {humanize(candidate.get('category'))}",
                "",
                f"**Fit:** {required_text(candidate, 'fit', f'evidence/writing.json.venue_fit.candidates[{index - 1}]')}",
                "",
                f"**Mismatch:** {required_text(candidate, 'mismatch', f'evidence/writing.json.venue_fit.candidates[{index - 1}]')}",
                "",
                f"**Changes that would improve fit:** {required_text(candidate, 'required_changes', f'evidence/writing.json.venue_fit.candidates[{index - 1}]')}",
                "",
                f"**Evidence:** [official scope]({required_text(candidate, 'official_scope_url', f'evidence/writing.json.venue_fit.candidates[{index - 1}]')}); "
                f"{comparator_links}; checked {required_text(candidate, 'evidence_date', f'evidence/writing.json.venue_fit.candidates[{index - 1}]')}",
            ])

    details = "\n\n".join(
        detail_block(index, row)
        for index, row in enumerate(writing_rows, start=1)
    )
    lines.extend(["", f"## Detailed Editing Comments ({len(writing_rows)})", ""])
    if details:
        lines.append(details)
    else:
        lines.append("No active editing comments remain.")
    rendered = "\n".join(lines).rstrip() + "\n"
    if ASSESSMENT_BOUNDARY_HEADING.search(rendered):
        raise ValueError(
            "canonical writing evidence must not create an author-facing Assessment Boundary section"
        )
    rendered_journal_sections = len(JOURNAL_FIT_HEADING.findall(rendered))
    if rendered_journal_sections != int(journal_requested):
        raise ValueError(
            "canonical writing evidence creates a journal-fit section inconsistent with run.json.requested_addons"
        )
    assert_author_facing_markdown_safe(rendered, "editing-comments.md")
    return rendered


QUICK_WRITING_PREAMBLE = (
    "# Editing comments\n\n"
    "These are the writing points that came up while reading the paper for its argument. "
    "They are not a complete copyedit.\n"
)


def has_writing_report(review_dir: Path, ledger: dict[str, Any], run: dict[str, Any]) -> bool:
    """Say whether the review delivers editing comments.

    A quick review does so for its editing comments, or for an opening that its
    reviewer wrote. The standard opening that an earlier run left is neither.
    """
    if run.get("mode") == "full" or active_rows(ledger, "writing"):
        return True
    path = review_dir / "editing-comments.md"
    if not path.exists():
        return False
    opening = without_navigation(path.read_text(encoding="utf-8")).split("## Detailed Editing Comments", 1)[0]
    return opening.split() != QUICK_WRITING_PREAMBLE.split()


def render_legacy_writing_report(
    review_dir: Path, ledger: dict[str, Any], *, quick: bool = False,
) -> str:
    """Preserve pre-v0.4 preambles for immutable and legacy-compatible packages.

    A quick review has no writing audit to build an assessment from, so it gets
    a short standard opening unless its reviewer wrote one.
    """
    destination = review_dir / "editing-comments.md"
    if destination.exists():
        existing = destination.read_text(encoding="utf-8")
    elif quick:
        existing = QUICK_WRITING_PREAMBLE
    else:
        raise ValueError("editing-comments.md preamble is required before deterministic detail generation")
    marker = "## Detailed Editing Comments"
    preamble = existing.split(marker, 1)[0].rstrip()
    # New editing comments exclude routine bibliography and citation-accuracy
    # checking. Strip either legacy reference section when normalizing a current
    # package, while leaving archived packages untouched unless regenerated.
    for heading in (
        "## References and citation integrity",
        "## Reference accuracy and citation support",
    ):
        preamble = re.sub(
            rf"^{re.escape(heading)}\s*$[\s\S]*?(?=^## |\Z)",
            "",
            preamble,
            flags=re.MULTILINE,
        ).rstrip()
    preamble = re.sub(r"^# Writing and reference report\s*$", "# Editing comments", preamble, flags=re.MULTILINE)
    preamble = add_navigation(preamble, include_writing=True)
    writing = active_rows(ledger, "writing")
    details = "\n\n".join(detail_block(index, row) for index, row in enumerate(writing, start=1))
    rendered = f"{preamble}\n\n## Detailed Editing Comments ({len(writing)})\n\n{details}\n"
    assert_author_facing_markdown_safe(rendered, "editing-comments.md")
    return rendered


def render_writing_report(
    review_dir: Path,
    ledger: dict[str, Any],
    writing_audit: dict[str, Any] | None = None,
    run: dict[str, Any] | None = None,
) -> str:
    """Dispatch to canonical v0.4 rendering while retaining legacy replay."""
    if writing_audit is None:
        audit_path = review_dir / "evidence" / "writing.json"
        writing_audit = load(audit_path) if audit_path.exists() else None
    if writing_audit is not None and writing_audit.get("schema_version") == "0.4":
        if run is None:
            run = load(review_dir / "run.json")
        return render_current_writing_report(ledger, writing_audit, run)
    return render_legacy_writing_report(
        review_dir, ledger, quick=run is not None and run.get("mode") == "quick",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review_dir", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        ledger = with_sections(args.review_dir, load(args.review_dir / "findings.json"))
        synthesis = load(args.review_dir / "synthesis.json")
        run = load(args.review_dir / "run.json")
        contract = ledger.get("schema_version")
        if contract not in {"0.3", "0.4"} or synthesis.get("review_contract_version") not in {"0.3", "0.4"}:
            raise ValueError("generate_reports.py requires the v0.3 or v0.4 contract")
        writing_path = args.review_dir / "editing-comments.md"
        include_writing = has_writing_report(args.review_dir, ledger, run)
        writing_audit_path = args.review_dir / "evidence" / "writing.json"
        writing_audit = load(writing_audit_path) if writing_audit_path.exists() else None
        external_sources_path = args.review_dir / "evidence" / "external-sources.json"
        external_sources = load(external_sources_path) if external_sources_path.exists() else None
        frozen_legacy_receipt = False
        finalization_path = args.review_dir / "finalization.json"
        if finalization_path.exists():
            finalization = load(finalization_path)
            receipt_version = finalization.get("schema_version")
            frozen_legacy_receipt = receipt_version == "0.1" or (
                receipt_version == "0.2" and run.get("mode") == "full"
            )
        if (
            contract == "0.4"
            and run.get("mode") == "full"
            and not frozen_legacy_receipt
            and (writing_audit is None or writing_audit.get("schema_version") != "0.4")
        ):
            raise ValueError(
                "current v0.4 full report generation requires evidence/writing.json schema_version 0.4"
            )
        manifest_path = args.review_dir / "review-manifest.json"
        round_reconciliation = None
        if run.get("prior_round") is not None:
            round_reconciliation = load(
                args.review_dir / "evidence" / "round-reconciliation.json"
            )
            if round_reconciliation.get("review_id") != run.get("review_id"):
                raise ValueError(
                    "evidence/round-reconciliation.json review_id differs from run.json"
                )
        manifest_output = json.dumps(
            canonical_manifest(args.review_dir, ledger, include_writing),
            indent=2,
            ensure_ascii=False,
        ) + "\n"
        set_aside = set_aside_comments(args.review_dir, run)
        if writing_audit is not None:
            writing_audit = printed_writing_audit(writing_audit, set_aside)
        if external_sources is not None:
            external_sources = printed_literature(external_sources, set_aside)
        if args.check:
            if not manifest_path.exists() or manifest_path.read_text(encoding="utf-8") != manifest_output:
                raise ValueError(f"{manifest_path} is not synchronized with the v0.3 document set")
        else:
            atomic_write_text(args.review_dir, "review-manifest.json", manifest_output)
        outputs = {
            args.review_dir / "report.md": render_report(
                ledger,
                synthesis,
                include_writing,
                round_reconciliation,
                external_sources,
                run,
                manuscript_text(args.review_dir) if external_sources else "",
                set_aside.values(),
            ),
            args.review_dir / "README.md": render_landing_page(
                args.review_dir,
                ledger,
                synthesis,
                run,
                include_writing,
            ),
        }
        if include_writing:
            outputs[writing_path] = render_writing_report(args.review_dir, ledger, writing_audit, run)
        elif writing_path.exists():
            if args.check:
                raise ValueError(f"{writing_path} has no editing comments and is not part of this review")
            writing_path.unlink()
        for destination, output in outputs.items():
            if args.check:
                existing = destination.read_text(encoding="utf-8") if destination.exists() else None
                if existing != output:
                    raise ValueError(f"{destination} is not synchronized with canonical JSON state")
            else:
                atomic_write_text(args.review_dir, destination.relative_to(args.review_dir), output)
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, IndexError, ValueError) as exc:
        parser.exit(1, f"report generation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    from cli_io import configure_utf8_stdio

    configure_utf8_stdio()
    raise SystemExit(main())
