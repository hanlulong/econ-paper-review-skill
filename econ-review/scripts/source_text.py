#!/usr/bin/env python3
"""Compare and display text taken from an ingested PDF.

The ingester writes one hidden marker before every text block of
``manuscript.md``. In a double-spaced manuscript each printed line is its own
block, so an ordinary sentence contains several markers. These helpers read
such a passage the way a person does: the markers are not part of the paper,
a line break inside a sentence is a space, and a word split at the end of a
line is one word. Between Chinese or Japanese characters a line break is
nothing at all, and a Korean line may end inside a word.
"""

from __future__ import annotations

import re

from east_asian import HANGUL, has_east_asian, one_width, running_text, whole_letters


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


# A line end that may stand inside a word: after a hyphen, dash or slash
# ("employ-" / "ment", "1990-" / "95"), and beside a Korean letter, unless a
# punctuation mark comes first.
_OPEN_LINE_END = re.compile(
    r"(?<=\w)(?P<dash>[-\u00ad\u2010\u2013\u2014/])[ \t]*\n\s*(?=\w)"
    rf"|(?<=[^\s.,;:?!])[ \t]*\n\s*(?=[{HANGUL}])|(?<=[{HANGUL}])[ \t]*\n\s*(?=\S)"
)


def blank_running_heads(value: str) -> str:
    """Return *value* with spaces for its running heads, so that every position still holds."""
    return _RUNNING_TEXT.sub(lambda head: re.sub(r"\S", " ", head.group(0)), value)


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
    keep it or drop it. Nor does it say whether a Korean line ends inside a word,
    so the quotation may have a space there or none. Full-width digits, letters
    and signs, as in "１２．５％", may be written in the ordinary way.
    """
    def reading(text: str) -> str:
        # The line ends go first, because no space belongs after "，".
        # Half-width "ﾃﾞ" becomes two characters, which are put together again.
        return whole_letters(one_width(running_text(text)))

    quoted, plain = (whole_letters(drop_pdf_markers(text)) for text in (content, canonical))
    quoted = reading(quoted)
    if quoted == reading(plain):
        return True
    pattern, end = "", 0
    for match in _OPEN_LINE_END.finditer(plain):
        joint = " ?"
        if dash := match["dash"]:
            joint = re.escape(dash) + joint
            sides = plain[match.start() - 1] + plain[match.end()]
            if dash in "-\u00ad\u2010" and sides.isalpha() and not has_east_asian(sides):
                joint = f"(?:{joint})?"
        pattern += re.escape(reading(plain[end:match.start()])) + joint
        end = match.end()
    return end > 0 and re.fullmatch(pattern + re.escape(reading(plain[end:])), quoted) is not None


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
