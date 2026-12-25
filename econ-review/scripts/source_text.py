#!/usr/bin/env python3
"""Compare and display text taken from an ingested PDF.

The ingester writes one hidden marker before every text block of
``manuscript.md``. In a double-spaced manuscript each printed line is its own
block, so an ordinary sentence contains several markers. These helpers read
such a passage the way a person does: the markers are not part of the paper,
and a line break inside a sentence is a space.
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


def drop_pdf_markers(value: str) -> str:
    """Return *value* without ingestion markers and running heads."""
    if not PDF_MARKER.search(value):
        return value
    return _MARKER_RUN.sub("\n", _RUNNING_TEXT.sub("", value)).strip()


def matches_source_text(content: object, canonical: object) -> bool:
    """Whether *content* quotes *canonical* exactly.

    A passage inside one block must match character for character. A passage
    that runs over several blocks may leave out the markers between them and
    may write a line break as a space.
    """
    if content == canonical:
        return True
    if not isinstance(content, str) or not isinstance(canonical, str) or not PDF_MARKER.search(canonical):
        return False
    return drop_pdf_markers(content).split() == drop_pdf_markers(canonical).split()
