#!/usr/bin/env python3
"""Compare and display text taken from an ingested PDF.

The ingester writes one hidden marker before every text block of
``manuscript.md``. In a double-spaced manuscript each printed line is its own
block, so an ordinary sentence contains several markers. These helpers read
such a passage the way a person does: the markers are not part of the paper,
a line break inside a sentence is a space, and a word split at the end of a
line is one word.
"""

from __future__ import annotations

import re


_MARKER = r"<!-- (?:PDF page \d+|SRC-\d{2,}-PDF-B\d{4,};[^<>]*) -->"
PDF_MARKER = re.compile(_MARKER)
# A heading block carries a Markdown prefix after its marker; the prefix is not
# in the paper either.
_MARKER_RUN = re.compile(rf"\s*(?:{_MARKER}\s*)+(?:## (?=\S))?")
# Running heads and page numbers interrupt a sentence that continues on the
# next page. The ingester names them in the marker so they can be passed over.
_RUNNING_TEXT = re.compile(
    rf"<!-- SRC-\d{{2,}}-PDF-B\d{{4,}};[^<>]*; kind=header_footer -->.*?(?={_MARKER}|\Z)",
    re.DOTALL,
)


# A hyphen, dash or slash at the end of a line: "employ-" / "ment", "1990-" / "95".
_LINE_END_DASH = re.compile(r"(?<=\w)([-\u00ad\u2010\u2013\u2014/])[ \t]*\n\s*(?=\w)")


def drop_pdf_markers(value: str) -> str:
    """Return *value* without ingestion markers and running heads."""
    if not PDF_MARKER.search(value):
        return value
    return _MARKER_RUN.sub("\n", _RUNNING_TEXT.sub("", value)).strip()


def same_passage(content: str, canonical: str) -> bool:
    """Whether *content* is *canonical* read as running text.

    Markers are ignored and a line break may be written as a space. The text
    layer does not say whether the hyphen of a split word belongs to the word
    ("labor-market") or only to the line ("employ-ment"), so the quotation may
    keep it or drop it.
    """
    quoted = " ".join(drop_pdf_markers(content).split())
    plain = drop_pdf_markers(canonical)
    if quoted == " ".join(plain.split()):
        return True
    pattern, end = "", 0
    for match in _LINE_END_DASH.finditer(plain):
        dash = re.escape(match.group(1)) + " ?"
        split_word = (
            match.group(1) in "-\u00ad\u2010" and plain[match.start() - 1].isalpha() and plain[match.end()].isalpha()
        )
        pattern += re.escape(" ".join(plain[end:match.start()].split())) + (f"(?:{dash})?" if split_word else dash)
        end = match.end()
    return end > 0 and re.fullmatch(pattern + re.escape(" ".join(plain[end:].split())), quoted) is not None


def matches_source_text(content: object, canonical: object) -> bool:
    """Whether *content* quotes *canonical* exactly.

    A passage inside one block must match character for character. A passage
    that runs over several blocks is compared as running text.
    """
    if content == canonical:
        return True
    if not isinstance(content, str) or not isinstance(canonical, str) or not PDF_MARKER.search(canonical):
        return False
    return same_passage(content, canonical)
