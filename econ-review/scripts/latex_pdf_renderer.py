#!/usr/bin/env python3
"""Render econ-review Markdown as a professional, deterministic LaTeX PDF.

The renderer deliberately implements the small Markdown grammar emitted by the
review package instead of executing raw TeX or requiring Pandoc.  It compiles
inside a disposable directory, disables shell escape, and accepts a PDF only
after strict log diagnostics pass.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date, datetime, time as datetime_time, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence
from urllib.parse import quote as percent_encode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from east_asian import (  # noqa: E402
    EAST_ASIAN, RIGHT_TO_LEFT, UNSPACED, WORD_CHARACTER, columns as printed_width, has_east_asian, is_east_asian,
    join_lines, main_script, may_break, missing_characters, printable_form, script_of, space_between,
)


DEFAULT_TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "review-report-template.tex"
EAST_ASIAN_SETUP = DEFAULT_TEMPLATE.with_name("review-report-east-asian.tex")
BUNDLED_FONTS = DEFAULT_TEMPLATE.with_name("fonts")
SUPPORTED_RENDERERS = ("auto", "latexmk-lualatex", "lualatex", "tectonic")

NAVIGATION_BLOCK = re.compile(
    r"<!--\s*review-navigation:start\s*-->.*?"
    r"<!--\s*review-navigation:end\s*-->",
    re.IGNORECASE | re.DOTALL,
)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
# Only real element names with quoted attributes, on one line.  Anything looser
# reads ``i<j`` or ``p<c`` as a tag and deletes the text up to the next ``>``.
HTML_TAG = re.compile(
    r"</?(?P<name>a|b|big|blockquote|br|center|code|col|colgroup|dd|del|details|div|dl|dt|em|figcaption|"
    r"figure|font|h[1-6]|hr|i|img|ins|kbd|li|mark|ol|p|pre|s|section|small|span|strong|sub|summary|sup|"
    r"table|tbody|td|tfoot|th|thead|tr|tt|u|ul)"
    r"(?:[ \t]+[A-Za-z][A-Za-z0-9-]*=(?:\"[^\"\n]*\"|'[^'\n]*'))*[ \t]*/?>",
    re.IGNORECASE,
)
HTML_ONLY_LINE = re.compile(rf"(?:{HTML_TAG.pattern.replace('?P<name>', '?:')}\s*)+", re.IGNORECASE)
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
LIST_ITEM = re.compile(r"^(?P<indent>[ \t]*)(?P<marker>[-+*]|\d+[.)])[ \t]+(?P<body>.+)$")
TASK_ITEM = re.compile(r"^\[(?P<state>[ xX])\][ \t]+(?P<body>.+)$")
TABLE_DIVIDER = re.compile(r"^:?-{3,}:?$")
FENCE = re.compile(r"^[ \t]*(```+|~~~+)(.*)$")
THEMATIC_BREAK = re.compile(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$")
PREFIX = re.compile(
    r"^\[(?:Reviewer observation|Reviewer comparison|Figure observation|"
    r"Table observation|Checked absence|Computation|Rendered transcription)\]\s*",
    re.IGNORECASE,
)
LEGACY_WRITING = re.compile(r"\bWriting report\b", re.IGNORECASE)
LEGACY_DETAILED_WRITING = re.compile(r"\bDetailed Writing Comments\b", re.IGNORECASE)
FINDING_ID = re.compile(r"<!--\s*finding_id:\s*(\S+)\s*-->")
# Comment lines in the TeX source that say which document and which comment the
# next lines come from, so that a layout problem can name them.
DOCUMENT_MARK = "% review document: "
PLACE_MARK = "% review place: "
REVISION_ID = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+:\s*(.+)$")
PRIORITY_HEADING = re.compile(r"^P([0-9]+)\s*[\u2012\u2013\u2014-]\s*(.+)$", re.IGNORECASE)

# Explicit math spans are copied into the TeX source verbatim, so they are
# checked against an allowlist rather than a denylist: TeX has too many ways
# to read files or build control sequences (``\InputIfFileExists``,
# ``\makeatletter\@input``, ``\csname``, ``\luafunction``, ``^^5c`` escapes)
# for a denylist to stay complete.  Every control word below is a
# math-typesetting command defined by the bundled template (LaTeX, amsmath,
# and unicode-math) that typesets cleanly in both bundled math fonts; none
# reads files, writes files, runs Lua, changes category codes, or builds a
# control-sequence name from span text.  That last rule excludes ``\not``
# (unicode-math looks up and runs ``\not<argument>`` or ``\n<argument>``)
# and ``\smash`` (amsmath runs ``\mb@<optional argument>``); write
# ``\neq``, ``\notin``, ``\nleq`` and the other negated symbols instead.
# ``tests/test_latex_pdf_renderer.py`` typesets every word in the template.
MATH_CONTROL_WORDS = frozenset(
    """
    alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota
    kappa varkappa lambda mu nu xi omicron pi varpi rho varrho sigma varsigma
    tau upsilon phi varphi chi psi omega
    Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
    varGamma varDelta varTheta varLambda varXi varPi varSigma varUpsilon
    varPhi varPsi varOmega
    aleph beth gimel daleth ell hbar hslash imath jmath wp Re Im partial nabla
    infty emptyset varnothing forall exists nexists neg lnot top bot angle
    measuredangle sphericalangle prime backprime triangle
    surd flat natural sharp clubsuit
    diamondsuit heartsuit spadesuit complement eth mho
    dag ddag
    pm mp times div cdot cdotp ldotp ast star circ bullet cap cup sqcap sqcup
    vee wedge lor land setminus wr oplus ominus otimes
    oslash odot bigcirc dagger ddagger amalg uplus
    triangleleft triangleright boxplus boxminus boxtimes boxdot dotplus ltimes
    rtimes curlyvee curlywedge
    leq le geq ge neq ne equiv approx approxeq sim simeq backsim cong propto
    prec succ preceq succeq ll gg lll ggg subset supset subseteq supseteq
    subsetneq supsetneq nsubseteq nsupseteq sqsubset
    sqsupset sqsubseteq sqsupseteq in ni notin owns vdash dashv models vDash
    Vdash perp mid nmid parallel nparallel smile frown asymp doteq bowtie
    leqslant geqslant lesssim gtrsim lneq gneq lneqq
    gneqq leqq geqq nleq ngeq nless ngtr nsim ncong triangleq coloneq eqcolon
    vartriangleleft vartriangleright trianglelefteq trianglerighteq precsim
    succsim preccurlyeq succcurlyeq curlyeqprec
    curlyeqsucc therefore because between lessgtr gtrless
    lesseqgtr gtreqless eqsim circeq risingdotseq fallingdotseq
    to gets leftarrow rightarrow Leftarrow Rightarrow leftrightarrow
    Leftrightarrow longleftarrow longrightarrow Longleftarrow Longrightarrow
    longleftrightarrow Longleftrightarrow mapsto longmapsto uparrow downarrow
    Uparrow Downarrow updownarrow Updownarrow nearrow searrow swarrow nwarrow
    hookleftarrow hookrightarrow implies impliedby iff rightleftharpoons
    leftrightharpoons rightharpoonup rightharpoondown leftharpoonup
    leftharpoondown upharpoonleft upharpoonright downharpoonleft
    downharpoonright twoheadrightarrow twoheadleftarrow rightsquigarrow
    nrightarrow nleftarrow nRightarrow nLeftarrow nleftrightarrow
    nLeftrightarrow leftleftarrows rightrightarrows leftrightarrows
    rightleftarrows Lsh Rsh looparrowleft looparrowright curvearrowleft
    curvearrowright xrightarrow xleftarrow
    sum prod coprod int iint iiint oint bigcup bigcap bigoplus bigotimes
    bigodot bigvee bigwedge bigsqcup biguplus
    arccos arcsin arctan arg cos cosh cot coth csc deg det dim exp gcd hom inf
    ker lg lim liminf limsup ln log max min Pr sec sin sinh sup tan tanh
    injlim projlim varliminf varlimsup operatorname bmod pmod pod mod
    hat widehat check widecheck tilde widetilde acute grave dot ddot dddot
    ddddot breve bar vec overline underline overbrace underbrace
    overrightarrow overleftarrow overleftrightarrow underrightarrow
    underleftarrow underleftrightarrow mathring
    mathrm mathbf mathit mathsf mathtt mathcal mathbb mathfrak mathscr
    mathnormal mathbfit mathbfcal mathbfscr mathbffrak mathbfsf boldsymbol
    symbf symrm symit symsf symtt symcal symbb symfrak symscr symup symbfit
    symbfup symnormal text textrm textbf textit textsf texttt textnormal
    textup textsl emph mbox
    frac dfrac tfrac cfrac binom dbinom tbinom genfrac sqrt root of over
    choose atop left right middle big Big bigg Bigg bigl bigr Bigl Bigr biggl
    biggr Biggl Biggr bigm Bigm biggm Biggm overset underset stackrel substack
    sideset limits nolimits notag nonumber displaystyle textstyle scriptstyle
    scriptscriptstyle phantom vphantom hphantom mathstrut boxed cdots
    ldots hdots dots dotsc dotsb dotsm dotsi dotso vdots ddots colon quad qquad
    enspace thinspace medspace thickspace negthinspace negmedspace
    negthickspace mathop mathbin mathrel mathord mathpunct mathopen mathclose
    mathinner langle rangle lceil rceil lfloor rfloor lvert rvert lVert
    rVert vert Vert backslash lbrace rbrace lbrack rbrack ulcorner urcorner
    llcorner lrcorner
    """.split()
)
# Single-character control symbols that only typeset spacing, delimiters, or
# escaped specials.  Every other control symbol (``\@``, ``\^``, ``\'``, ...)
# is rejected.
MATH_CONTROL_SYMBOLS = frozenset(",:;!> {}|\\%#&$_/\n\t")
# Defence in depth: names that must never be allowlisted, even by mistake.
# ``tests/test_latex_pdf_renderer.py`` asserts the allowlist stays disjoint.
FORBIDDEN_MATH_CONTROL_WORD = re.compile(
    r"^(?:lua|input|include|IfFileExists|read|expandafter|csname|makeat|"
    r"directlua|latelua|write|immediate|open|catcode|scantokens|def|edef|"
    r"gdef|xdef|let|futurelet|special|shipout|every|pdfextension|"
    r"usepackage|documentclass|newcommand|renewcommand|ExplSyntax|ShellEscape|"
    # Exact names: these build a control-sequence name from their argument.
    r"(?:not|smash)\Z)",
    re.IGNORECASE,
)
# A TeX control sequence: a backslash followed by a run of letters (in
# LuaLaTeX, non-ASCII letters have category code 11 too, so any non-ASCII
# character is treated as part of the name and rejects it), by exactly one
# other character, or by nothing at the end of the span.
MATH_CONTROL_SEQUENCE = re.compile(r"\\(?:([A-Za-z\u0080-\U0010ffff]+)|(.)|\Z)", re.DOTALL)
# ``^^5c`` and its variants synthesize arbitrary characters (including a
# backslash) when TeX reads input, so they may not appear in a math span.
# ``@`` is rejected because it is the letter of internal kernel commands such
# as ``\@input``.  Raw control characters have no place in typeset math.
MATH_UNSAFE_CHARACTERS = re.compile(r"\^\^|@|[\x00-\x08\x0b-\x1f\x7f]")
# The braced name that follows ``\begin`` or ``\end``.
MATH_ENVIRONMENT_ARGUMENT = re.compile(r"\s*\{([^{}]+)\}")
SAFE_MATH_ENVIRONMENTS = frozenset(
    {"aligned", "alignedat", "cases", "matrix", "pmatrix", "bmatrix", "smallmatrix", "split", "gathered"}
)
MISSING_CHARACTER = re.compile(r"Missing character: There is no ([^\x00-\x7f]+)(?: \(U\+[0-9A-F]+\))? in font(.*)")
# Letters such as an italic beta, which PDF files use in formulas. The double-struck
# ones, such as 𝔼, are left out, because the bundled fonts have them.
MATH_LETTER = re.compile("[\U0001d400-\U0001d537\U0001d56c-\U0001d7d7\U0001d7e2-\U0001d7ff]")
# A formula in the TeX source, or a comment line that names a place in the messages.
NOT_TEXT = re.compile(
    r"(^%[^\n]*|(?<!\\)\$.*?(?<!\\)\$|\\\(.*?\\\)|\\\[\n.*?\n\\\])", re.MULTILINE | re.DOTALL,
)
TEX_ERROR = re.compile(r"^(?:\./)?review\.tex:(?P<line>\d+): (?P<message>.+)$", re.MULTILINE)
MISSING_FROM_TEX = re.compile(r"File `(?P<file>[^'\n]+)' not found|The font \"(?P<font>[^\"\n]+)\" cannot")
MISSING_GLYPH_PATTERNS = (
    re.compile(r"Missing character: There is no .+ in font", re.IGNORECASE),
    re.compile(r"missing glyph", re.IGNORECASE),
    re.compile(r"glyph .+ not found", re.IGNORECASE),
)
UNDEFINED_PATTERNS = (
    re.compile(r"Undefined control sequence", re.IGNORECASE),
    re.compile(r"LaTeX Warning: Reference .+ undefined", re.IGNORECASE),
    re.compile(r"LaTeX Warning: Citation .+ undefined", re.IGNORECASE),
    re.compile(r"There were undefined references", re.IGNORECASE),
    re.compile(r"There were undefined citations", re.IGNORECASE),
)
OVERFULL = re.compile(
    r"Overfull \\(?P<kind>[hv])box \((?P<points>[0-9]+(?:\.[0-9]+)?)pt too (?:wide|high)\)"
    r"(?:[^\n]*? at lines? (?P<line>\d+))?",
    re.IGNORECASE,
)

# Reports should delimit mathematics explicitly, but legacy reviews and quoted
# manuscript text sometimes contain unmistakable TeX-style symbols without
# ``$...$``.  Recognize only conservative mathematical shapes: single-letter,
# Greek, or uppercase identifiers with subscripts; simple fractions of those
# identifiers; derivatives; and standard variance/covariance calls.  Ordinary
# snake_case prose and filenames deliberately remain prose.
_MATH_BASE = r"(?:[A-Z][A-Z0-9]*|[A-Za-z]|[\u0370-\u03ff])"
_MATH_SUBSCRIPT = r"_(?:\{[A-Za-z0-9, +*/\-\u0370-\u03ff]+\}|[A-Za-z0-9\u0370-\u03ff]+)"
BARE_MATH_TOKEN = re.compile(
    rf"(?<![\\$])(?<!{WORD_CHARACTER})(?P<math>"
    rf"(?:Var|Cov|Corr)\([A-Za-z0-9_,.+\-*/^'|\u0370-\u03ff]{{1,80}}\)"
    rf"|d{_MATH_BASE}/d{_MATH_BASE}(?:{_MATH_SUBSCRIPT})?"
    rf"|(?:\d+/)?{_MATH_BASE}{_MATH_SUBSCRIPT}"
    rf")(?!{WORD_CHARACTER})"
)


class LatexRenderError(RuntimeError):
    """Raised when no safe renderer produces an acceptable PDF."""


class LatexInstallError(LatexRenderError):
    """Raised when the TeX installation lacks a package or font that every report needs."""


@dataclass(frozen=True)
class ReviewDocument:
    """One author-facing Markdown document included in the PDF."""

    title: str
    markdown: str
    role: str = "report"
    source_name: str = ""


@dataclass(frozen=True)
class RenderAttempt:
    renderer: str
    return_code: int
    outcome: str


@dataclass(frozen=True)
class RenderProfile:
    """Machine-readable provenance for integration-owned receipts."""

    renderer: str
    engine: str
    compiler_version: str
    page_count: int | None
    page_size: str
    document_count: int
    source_date_epoch: int
    template_sha256: str
    latex_sha256: str
    pdf_sha256: str
    diagnostics: tuple[str, ...]
    attempts: tuple[RenderAttempt, ...]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class RenderResult:
    pdf_bytes: bytes
    profile: RenderProfile
    log_summary: str


@dataclass(frozen=True)
class _Toolchain:
    name: str
    engine: str
    executable: str


def _tex_escape(text: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "$": r"\$",
        "&": r"\&",
        "#": r"\#",
        "%": r"\%",
        "_": r"\_",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(character, character) for character in text)


# Where a web address, a variable name, or a long unspaced formula may continue
# on the next line: after an operator or punctuation, though never inside a
# number, or inside a run of more than 16 letters.  Without these the line runs
# into the margin and the PDF is refused.
BREAK_POINT = re.compile(
    r"(?<=[=+*/,;:&?.-])(?<!\d[.,](?=\d))(?=[^\s=+*/,;:&?.-])"
    r"|(?<=_)(?=[A-Za-z]{2})|(?<=[^\W_]{16})(?=[^\W_])"
)
CODE_BREAK_POINT = re.compile(rf"(?=\s)|{BREAK_POINT.pattern}")
# TeX hyphenates a long word made of letters.  It cannot break a variable name.
LONG_WORD = re.compile(
    r"\S{40,}|(?<!\S)(?=\S{16,})\S*?(?:[\d_=+*/]|\w[,;:&?.]\w)\S*"
)
# A justified line without spaces cannot stretch, so a break there also lets
# the line end short.  The two glues cancel when no break is taken.  The
# penalty makes a break between words the first choice.
SOFT_BREAK = r"\nobreak\hskip0pt plus5em\penalty100\hskip0pt plus-5em{}"


def _tex_breakable(word: str) -> str:
    """Escape one long literal word and let it break across lines."""
    return SOFT_BREAK.join(_tex_text(piece, literal=True) for piece in BREAK_POINT.split(word))


EAST_ASIAN_RUN = re.compile(f"([{EAST_ASIAN}]+)")


def _tex_joint(before: str, after: str) -> str:
    """The TeX between two characters: a space, a place where the line may end, both, or nothing."""
    if before.isspace() or after.isspace():
        return ""
    space = space_between(before, after)
    if may_break(before, after):
        return rf"\Rspace{{{space:g}}}"
    return rf"\nobreak\Rspace{{{space:g}}}" if space else ""


def _tex_run(run: str) -> str:
    """Typeset Chinese, Japanese, or Korean text.

    A run that several languages could have written names none.  It gets the
    main language of the report when the source is complete.
    """
    characters = "".join(
        rf"{_tex_joint(before, character)}\Rchar{{{character}}}" for before, character in zip(" " + run, run)
    )
    return rf"\ReviewText{{{script_of(run)}}}{{{characters}}}"


def _by_script(text: str, latin: Callable[[str], str]) -> str:
    """Typeset each run of East Asian text in its fonts; *latin* escapes the text between."""
    if not has_east_asian(text):
        return latin(text)
    output: list[str] = []
    before = " "
    for piece in filter(None, EAST_ASIAN_RUN.split(text)):
        output.append(_tex_joint(before, piece[0]))
        output.append(_tex_run(piece) if is_east_asian(piece[0]) else latin(piece))
        before = piece[-1]
    return "".join(output)


def _tex_code(code: str) -> str:
    """Escape code, which may continue on the next line at a space or an operator."""
    return _by_script(code, lambda text: SOFT_BREAK.join(map(_tex_escape, CODE_BREAK_POINT.split(text))))


def _tex_words(text: str, *, literal: bool = False) -> str:
    """Escape text and let it break across lines."""
    return _by_script(text, lambda latin: _tex_latin(latin, literal=literal))


def _tex_latin(text: str, *, literal: bool = False) -> str:
    """Escape text and let its long names and formulas break across lines."""
    output: list[str] = []
    position = 0
    for match in LONG_WORD.finditer(text):
        output.append(_tex_text(text[position:match.start()], literal=literal))
        output.append(_tex_breakable(match.group(0)))
        position = match.end()
    output.append(_tex_text(text[position:], literal=literal))
    return "".join(output)


def _tex_text(text: str, *, literal: bool = False) -> str:
    """Escape visible text and stop font ligatures from changing characters.

    The text fonts turn ``"`` into a closing quotation mark and ``<<`` into a
    guillemet.  *literal* text, a quotation, also keeps its typed dashes and
    quotation marks, so a correction to one of them stays visible.
    """
    pairs = "-`'<>," if literal else "<>,"
    escaped = re.sub(rf"([{pairs}])(?=\1)", r"\1{\\kern0pt}", _tex_escape(text))
    return escaped.replace('"', r"\textquotedbl{}")


def _tex_url(url: str) -> str:
    """Escape an encoded link target so that the PDF opens exactly this address."""
    return re.sub(r"[%#&_]", r"\\\g<0>", url).replace("~", r"\string~")


@dataclass(frozen=True)
class InlineToken:
    """One piece of inline Markdown, as both PDF renderers read it.

    ``kind`` is text, math, code, strong, emphasis, link, url, or image.  The
    ``text`` of a strong, emphasis, or link token is Markdown to parse again.
    ``quoted`` marks words quoted from the manuscript.  ``url`` is percent
    encoded, because a PDF link holds ASCII only.
    """

    kind: str
    text: str
    url: str = ""
    source: str = ""
    quoted: bool = False


# After two letters: ``X'X`` is a matrix product and ``f'`` a derivative.
APOSTROPHE = re.compile(r"(?<=[^\W\d_]{2})'(?=[^\W\d_])|^'(?=s\b)|(?<=[^\W\d_]s)'(?!\w)")
# A phrase in single quotation marks.  The mark after ``firms'`` opens nothing.
SINGLE_QUOTED = re.compile(r"(?<![\w'])'(?=[^\W\d_])([^']*(?:(?<=\w)'(?=\w)[^']*)*)(?<=\S)'(?!\w)")
AMOUNT = re.compile(r"\.?\d[^\\^_=]*")
# "−1万元" is money, but "-1期" is one period before.
SIGNED_AMOUNT = re.compile(r"[-+\u2212\uff0d]\.?\d[\d.,]*\s*[百千万萬亿億兆元圆圓円천만억조원][^\\^_=]*")
# Old journal addresses contain ``<`` and ``>`` themselves (``14:5<563::AID-JAE>``).
ANGLE_TARGET = re.compile(r"[ \t]*<([^<>\n]*|\S*?)>(?=(?:\s+\"[^\"]*\")?\s*\))")
TARGET_END = re.compile(r"(?:\s+\"[^\"]*\")?\s*\)")
RELATIVE_TARGET = re.compile(r"#\S+|\.{0,2}/\S+|[^\s#]+\.[A-Za-z][A-Za-z0-9]{0,4}(?:#\S*)?")
ANGLE_URL = re.compile(r"<((?:https?://|mailto:)[^\s<>]+)>", re.IGNORECASE)
ENTITY = re.compile(r"&(lt|gt|amp|quot|nbsp);")
ENTITY_TEXT = {"lt": "<", "gt": ">", "amp": "&", "quot": '"', "nbsp": " "}
BARE_URL = re.compile(r"https?://[!-;=?-_a-~]+", re.IGNORECASE)


def _math_span(text: str, index: int) -> tuple[str, int] | None:
    """Return the content and end of explicit math that opens at *index*."""
    opener = next((mark for mark in ("\\(", "$$", "$") if text.startswith(mark, index)), None)
    if opener is None:
        return None
    closer = "\\)" if opener == "\\(" else opener
    start = index + len(opener)
    end = _find_closing(text, closer, start)
    if end <= start:
        return None
    content = text[start:end]
    after = end + len(closer)
    if closer == "$" and re.match(r"\.?\d", text[after:]) and AMOUNT.fullmatch(content):
        # ``$20,000-$30,000`` and ``$.25-$.50`` are money, but ``$-$0.8`` and ``$<$0.05`` are math.
        return None
    if (
        closer == "$" and has_east_asian(content) and (AMOUNT.fullmatch(content) or SIGNED_AMOUNT.fullmatch(content))
        and re.match(rf"\\|{WORD_CHARACTER}|[-+\u2212\uff0d]\.?\d", text[after:])
    ):
        # Money and a formula, with no space between: ``$14万元，系数$\beta$``.
        return None
    if closer == "$" and (content[0].isspace() or content[-1].isspace() or content[-1] in "([“"):
        return None
    return content, after


def _code_span(text: str, index: int) -> tuple[str, int] | None:
    """Return the content and end of a code span that opens at *index*."""
    if text[index] != "`" or text[index - 1:index] == "`":
        return None
    size = len(text) - index - len(text[index:].lstrip("`"))
    closing = re.compile(rf"(?<!`)`{{{size}}}(?!`)").search(text, index + size)
    return (text[index + size:closing.start()], closing.end()) if closing else None


def _strip_html_tags(text: str) -> str:
    """Drop HTML tags from prose; math, code, and every other ``<`` survive."""
    if "<" not in text:
        return text
    output: list[str] = []
    index = 0
    while index < len(text):
        tag = HTML_TAG.match(text, index)
        # ``a<b>c`` without a closing ``</b>`` is a pair of inequalities.
        if tag and (len(tag.group("name")) > 1 or f"</{tag.group('name')}>" in text):
            output.append(" " if tag.group("name").lower() == "br" else "")
            index = tag.end()
            continue
        span = _math_span(text, index) or _code_span(text, index)
        end = span[1] if span else index + (2 if text[index] == "\\" else 1)
        output.append(text[index:end])
        index = end
    return "".join(output)


def _is_word(character: str) -> bool:
    # Chinese and Japanese put no spaces around emphasis, so their characters
    # do not count as the inside of a word.
    return character.isalnum() and not is_east_asian(character)


def _after_number(text: str, index: int) -> bool:
    """Whether the mark at *index* follows a number, as a significance star does."""
    before = text[index - 1:index]
    # A Greek letter names a coefficient: ``β** for men``.
    return before.isdigit() or "\u0370" <= before <= "\u03ff" or (before != "" and before in ")]}%$")


def _emphasis_opens(text: str, start: int, end: int) -> bool:
    """Whether the ``*`` or ``_`` run at start:end can open emphasis.

    A star attached to a number or word (``0.031***``), or one that stands
    alone as in a table note (``** p<0.05``), is part of the text.  So are the
    marks of an unmarked formula: the star of ``p^*`` and the underscore of
    ``∑_{i=1}``.
    """
    before, after = text[start - 1:start], text[end:end + 1]
    if not after or after.isspace() or after in "),.;:]!?}" or before == "^":
        return False
    if text[start] == "_":
        return not before.isalnum() and after != "{"
    return not before or not (_is_word(before) or _after_number(text, start))


def _emphasis_closes(text: str, start: int, end: int) -> bool:
    before, after = text[start - 1:start], text[end:end + 1]
    if before.isspace() or before == "^":
        return False
    if text[start] == "_":
        return not after.isalnum() and after != "{"
    return before.isalnum() or not after or not _is_word(after)


def _quotation_opens(text: str, index: int, straight: bool) -> bool:
    """Whether the character at *index* opens a quotation inside the text."""
    if text[index] != '"':
        return text[index] == "“"
    return (
        not straight and '"' in text[index + 1:] and text[index + 1] != " "
        and (index == 0 or text[index - 1] in " ([—–-/" or is_east_asian(text[index - 1]))
    )


def _emphasis_end(
    text: str, index: int, size: int, *, quoted: bool, curly: int = 0, straight: bool = False,
) -> int:
    """Return the start of the marks that close a run of *size*, or -1.

    Bold titles can contain starred estimates.  A run right after a number
    therefore closes bold only when no clearer one follows.  In a quotation it
    leaves every mark in place, because the stars may be the author's estimate.

    Emphasis never crosses the edge of a quotation, of which *curly* and
    *straight* say whether one is open.  In “x^*” and “y^*” the two stars
    belong to two quotations, so they cannot be a pair.
    """
    marker = text[index]
    fallback = -1
    depth = curly + straight
    position = index + size
    inner = 0
    while position < len(text):
        character = text[position]
        if _quotation_opens(text, position, straight):
            inner += 1
            straight = straight or character == '"'
        elif character == "”" or (character == '"' and straight):
            if inner == 0 and depth:
                return fallback
            inner = max(0, inner - 1)
            straight = straight and character != '"'
        if character != marker:
            span = _math_span(text, position) or _code_span(text, position)
            position = span[1] if span else position + (2 if text[position] == "\\" else 1)
            continue
        end = position
        while end < len(text) and text[end] == marker:
            end += 1
        if inner:
            position = end
            continue
        length = end - position
        after_number = marker == "*" and _after_number(text, position)
        if _emphasis_closes(text, position, end):
            if after_number and quoted:
                return -1
            if length == size and (size != 2 or not after_number):
                return position
            if fallback < 0 and length >= size and (size == 2 or not after_number):
                fallback = end - size
        elif length == size and _emphasis_opens(text, position, end):
            break
        position = end
    return fallback


def _label_end(text: str, start: int) -> int:
    """Return the ``]`` that closes a link label, or -1; brackets may nest."""
    depth = 0
    index = start
    while index < len(text):
        span = _math_span(text, index) or _code_span(text, index)
        if span:
            index = span[1]
            continue
        if text[index] == "]":
            if depth == 0:
                return index
            depth -= 1
        elif text[index] == "[":
            depth += 1
        index += 2 if text[index] == "\\" else 1
    return -1


def _link_target(text: str, start: int) -> tuple[str, int] | None:
    """Parse ``<url>)`` or ``url)`` at *start*; return the address and the end."""
    angled = ANGLE_TARGET.match(text, start)
    if angled:
        url, index = angled.group(1), angled.end()
    else:
        index = start
        depth = 0
        while index < len(text) and not text[index].isspace():
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                if depth == 0:
                    break
                depth -= 1
            index += 2 if text[index] == "\\" else 1
        if depth:
            return None
        url = text[start:index]
    closing = TARGET_END.match(text, index)
    return (re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", url), closing.end()) if closing else None


def _bare_url(text: str, index: int) -> str:
    match = BARE_URL.match(text, index)
    if not match or _is_word(text[index - 1:index]):
        return ""
    url = match.group(0)
    while url[-1] in ".,;:!?'\"*])}" and not (url[-1] == ")" and url.count("(") >= url.count(")")):
        url = url[:-1]
    return url if _valid_external_url(url) else ""


def inline_tokens(text: str, *, quoted: bool = False) -> list[InlineToken]:
    """Split inline Markdown into the pieces that both PDF renderers print.

    Text inside quotation marks is treated as quoted.  The reviewer's own
    straight quotation marks and apostrophes print as curly ones; those inside
    a quotation stay as the manuscript has them.
    """
    text = _strip_html_tags(text)
    tokens: list[InlineToken] = []
    plain: list[str] = []
    curly = 0
    straight = False

    def add(kind: str, content: str, *, url: str = "", source: str = "") -> None:
        if plain:
            words = "".join(plain)
            if not in_quote:
                words = APOSTROPHE.sub("’", SINGLE_QUOTED.sub(r"‘\1’", words))
            tokens.append(InlineToken("text", words, quoted=in_quote))
            plain.clear()
        if content:
            url = percent_encode(url, safe="!#%&'()*+,/:;=?@[]~")
            tokens.append(InlineToken(kind, content, url=url, source=source, quoted=in_quote))

    index = 0
    while index < len(text):
        in_quote = quoted or curly > 0 or straight
        character = text[index]
        math = _math_span(text, index)
        if math:
            add("math", math[0], source=text[index:math[1]])
            index = math[1]
            continue
        code = _code_span(text, index)
        if code and not (in_quote and "'" in code[0]):
            # In a quotation from a TeX source, `this' is a pair of quotation marks.
            add("code", code[0])
            index = code[1]
            continue
        if character in "*_":
            end = index
            while end < len(text) and text[end] == character:
                end += 1
            size = end - index
            closing = -1
            # In a quotation, "地区*年份*行业" is a product and not emphasis.
            product = in_quote and size == 1 and all(map(is_east_asian, text[max(index - 1, 0):index] + text[end:end + 1]))
            if size <= (3 if character == "*" else 2) and not product and _emphasis_opens(text, index, end):
                closing = _emphasis_end(
                    text, index, size, quoted=in_quote, curly=curly, straight=straight,
                )
            if closing >= 0:
                content = text[end:closing]
                add("emphasis" if size == 1 else "strong", f"*{content}*" if size == 3 else content)
                index = closing + size
            else:
                plain.append(text[index:end])
                index = end
            continue
        if character == "[" or text.startswith("![", index):
            opening = index + (2 if character == "!" else 1)
            label_end = _label_end(text, opening)
            followed = label_end >= 0 and text.startswith("](", label_end)
            target = _link_target(text, label_end + 2) if followed else None
            if target:
                label = text[opening:label_end]
                external = _valid_external_url(target[0])
                if character == "!":
                    add("image", label.strip() or "Figure")
                    index = target[1]
                    continue
                # ``[0.01, 0.05](see Table 3)`` is an interval, not a link.
                if external or RELATIVE_TARGET.fullmatch(target[0]):
                    add("link", label, url=target[0] if external else "")
                    index = target[1]
                    continue
        angled = ANGLE_URL.match(text, index)
        url = angled.group(1) if angled else _bare_url(text, index)
        if url:
            add("url", url, url=url)
            index = angled.end() if angled else index + len(url)
            continue
        if character == "\\" and index + 1 < len(text) and text[index + 1] in r"\`*_{}[]()#+-.!$|<>%&":
            plain.append(text[index + 1])
            index += 2
            continue
        entity = ENTITY.match(text, index)
        if entity:
            plain.append(ENTITY_TEXT[entity.group(1)])
            index = entity.end()
            continue
        if _quotation_opens(text, index, straight):
            plain.append(character if in_quote else "“")
            add("text", "")
            curly += character == "“"
            straight = straight or character == '"'
        elif character == "”" or (character == '"' and straight):
            add("text", "")
            curly = max(0, curly - (character == "”"))
            straight = straight and character != '"'
            plain.append(character if quoted or curly or straight else "”")
        else:
            plain.append(character)
        index += 1
    in_quote = quoted or curly > 0 or straight
    add("text", "")
    return tokens


def _plain_markdown(text: str) -> str:
    pieces = [
        _plain_markdown(token.text) if token.kind in {"strong", "emphasis", "link"} else token.text
        for token in inline_tokens(text)
    ]
    return " ".join("".join(pieces).split())


def _safe_math(content: str) -> str:
    """Return an explicit math span, or reject it before compilation.

    Only allowlisted math control words, a few spacing/delimiter control
    symbols, and the ``SAFE_MATH_ENVIRONMENTS`` may appear.  Rejection names
    the offending token so the author-facing text can be rewritten as prose.
    """
    if "\x00" in content:
        raise LatexRenderError("NUL byte in an explicit math span")
    unsafe_character = MATH_UNSAFE_CHARACTERS.search(content)
    if unsafe_character:
        raise LatexRenderError(
            f"unsafe character {unsafe_character.group(0)!r} in an explicit math span"
        )
    # Scan once, left to right, exactly as TeX tokenizes: ``\\`` is one
    # control symbol, so ``\\begin{aligned}\input`` must not be read as an
    # environment followed by an escaped backslash.  Environment names are
    # validated at the position where TeX would read them.
    for match in MATH_CONTROL_SEQUENCE.finditer(content):
        word, symbol = match.group(1), match.group(2)
        if word in {"begin", "end"}:
            environment = MATH_ENVIRONMENT_ARGUMENT.match(content, match.end())
            if not environment or environment.group(1).strip() not in SAFE_MATH_ENVIRONMENTS:
                raise LatexRenderError("unsafe environment in an explicit math span")
            continue
        if word is not None:
            if word in MATH_CONTROL_WORDS and not FORBIDDEN_MATH_CONTROL_WORD.match(word):
                continue
            raise LatexRenderError(f"unsafe TeX command \\{word} in an explicit math span")
        if symbol is not None and symbol in MATH_CONTROL_SYMBOLS:
            continue
        raise LatexRenderError(
            f"unsafe TeX control symbol {match.group(0)!r} in an explicit math span"
        )
    # Outside control sequences, a bare ``%`` comments out the rest of the
    # line, a bare ``#`` is a macro-parameter character, and unbalanced braces
    # change the group structure; all three would surface only as an opaque
    # compile failure.
    residue = MATH_CONTROL_SEQUENCE.sub(" ", content)
    if "%" in residue:
        raise LatexRenderError("unescaped % in an explicit math span (write \\% for a percent sign)")
    if "#" in residue:
        raise LatexRenderError("unescaped # in an explicit math span (write \\# for a number sign)")
    depth = 0
    for character in residue:
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth < 0:
                break
    if depth != 0:
        raise LatexRenderError("unbalanced braces in an explicit math span")
    # The math font has no Chinese, Japanese, or Korean letters.
    return EAST_ASIAN_RUN.sub(lambda run: rf"{{\text{{{_tex_run(run.group(0))}}}}}", content)


def _can_typeset(content: str) -> bool:
    try:
        _safe_math(content)
    except LatexRenderError:
        return False
    return True


def _render_plain_text(text: str) -> str:
    """Escape prose while typesetting unmistakable bare math from legacy text."""
    output: list[str] = []
    position = 0
    for match in BARE_MATH_TOKEN.finditer(text):
        output.append(_tex_words(text[position:match.start()]))
        math = match.group("math")
        math = re.sub(r"^(Var|Cov|Corr)\(", r"\\operatorname{\1}(", math)
        math = re.sub(r"_([A-Za-z]{2,})(?![A-Za-z])", r"_{\\mathrm{\1}}", math)
        output.append("$" + _safe_math(math) + "$")
        position = match.end()
    output.append(_tex_words(text[position:]))
    return "".join(output)


def _valid_external_url(url: str) -> bool:
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return False
    return parsed.scheme.lower() in {"http", "https", "mailto"} and bool(parsed.path or parsed.netloc)


def _find_closing(text: str, delimiter: str, start: int) -> int:
    index = start
    while True:
        index = text.find(delimiter, index)
        if index < 0:
            return -1
        if index == 0 or text[index - 1] != "\\":
            return index
        index += len(delimiter)


def render_inline(text: str, *, quoted: bool = False, linked: bool = False) -> str:
    """Render the controlled inline Markdown grammar with strict TeX escaping.

    In a quotation only math that the source marks as math is typeset, so a
    correction such as ``B_t`` to ``$B_t$`` shows what the manuscript says.
    """
    output: list[str] = []
    before = " "
    for token in inline_tokens(text, quoted=quoted):
        # A line may also end where a formula, code, or bold text meets Chinese text.
        shown = "x" if token.kind == "math" else token.text
        output.append(_tex_joint(before, shown[0]))
        before = shown[-1]
        if token.kind == "text":
            output.append(
                _tex_words(token.text, literal=True) if token.quoted else _render_plain_text(token.text)
            )
        elif token.kind == "math":
            if token.quoted and not _can_typeset(token.text):
                # The reviewer may not reword a quotation, so the paper's own
                # macros print as source instead of stopping the report.
                output.append(_tex_words(token.source, literal=True))
            elif token.source.startswith("$$"):
                output.append(r"$\displaystyle " + _safe_math(token.text.strip()) + "$")
            else:
                delimiter = 1 if token.source.startswith("$") else 2
                output.append(
                    token.source[:delimiter] + _safe_math(token.text) + token.source[-delimiter:]
                )
        elif token.kind == "code":
            output.append(r"\texttt{" + _tex_code(token.text) + "}")
        elif token.kind == "image":
            output.append(r"\emph{" + _by_script(token.text, _tex_text) + "}")
        elif token.kind == "url":
            visible = _by_script(token.text, _tex_breakable)
            output.append(visible if linked else r"\href{" + _tex_url(token.url) + "}{" + visible + "}")
        else:
            content = render_inline(
                token.text, quoted=token.quoted, linked=linked or token.kind == "link"
            )
            if token.kind == "link":
                output.append(r"\href{" + _tex_url(token.url) + "}{" + content + "}" if token.url else content)
            else:
                output.append((r"\textbf{" if token.kind == "strong" else r"\emph{") + content + "}")
    return "".join(output)


def sanitize_markdown(markdown: str) -> str:
    """Remove navigation, hidden bindings, and legacy display labels."""
    text = markdown.replace("\r\n", "\n").replace("\r", "\n")
    text = NAVIGATION_BLOCK.sub("\n", text)
    text = HTML_COMMENT.sub("", text)
    text = LEGACY_DETAILED_WRITING.sub("Detailed Editing Comments", text)
    lines = []
    for line in text.splitlines():
        quote = re.match(r"^(\s*>\s*)(.*)$", line)
        if quote:
            line = quote.group(1) + PREFIX.sub("", quote.group(2))
        else:
            line = PREFIX.sub("", line)
        lines.append(line.rstrip())
    return "\n".join(lines).strip() + "\n"


def _strip_revision_workflow_paragraphs(markdown: str) -> str:
    """Keep viewer/export instructions out of the reader-facing PDF plan."""
    blocks = re.split(r"(\n[ \t]*\n)", markdown)
    kept: list[str] = []
    for block in blocks:
        folded = block.casefold()
        if "review desk" in folded or "review-actions.json" in folded:
            continue
        kept.append(block)
    return "".join(kept)


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    current: list[str] = []
    code = False
    for character in stripped:
        escaped = current[-1:] == ["\\"]
        if character == "`" and not escaped:
            code = not code
        if character == "|" and escaped:
            # ``\|`` is how a table row writes a plain ``|``.  The generators
            # write the norm bars ``\|`` as ``\\|``, which this restores.
            current[-1] = "|"
        elif character == "|" and not code:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(character)
    cells.append("".join(current).strip())
    return cells


def _is_table_start(lines: Sequence[str], index: int) -> bool:
    if index + 1 >= len(lines) or "|" not in lines[index] or "|" not in lines[index + 1]:
        return False
    dividers = _split_table_row(lines[index + 1])
    return bool(dividers) and all(TABLE_DIVIDER.fullmatch(cell.strip()) for cell in dividers)


def _table_tex(rows: Sequence[Sequence[str]]) -> str:
    columns = max(len(row) for row in rows)
    if columns < 1:
        return ""
    if columns <= 2:
        usable = 0.90
    elif columns == 3:
        usable = 0.86
    else:
        usable = 0.82
    width = usable / columns
    specification = "".join(
        rf">{{\RaggedRight\arraybackslash}}p{{{width:.4f}\textwidth}}"
        for _ in range(columns)
    )
    normalized = [list(row) + [""] * (columns - len(row)) for row in rows]
    if columns >= 5:
        # Portrait pages make five-or-more prose columns unreadably narrow.
        # Use a responsive stacked projection that preserves every header and
        # cell while remaining useful on both Letter and A4 pages.
        headers = normalized[0]
        output = [r"\begingroup", r"\small"]
        for row in normalized[1:]:
            lead = row[0] or headers[0]
            output.extend(
                [
                    r"\Needspace{11\baselineskip}",
                    r"\par\medskip",
                    r"{\sffamily\bfseries\color{ReviewInk} "
                    + render_inline(lead)
                    + r"}\par",
                    r"\smallskip",
                ]
            )
            for header, value in zip(headers[1:], row[1:]):
                if not value:
                    continue
                # This column lists the manuscript's own wordings side by side.
                quoted = header.strip().casefold() == "variants checked"
                output.append(
                    r"\textbf{" + render_inline(header) + r".} "
                    + render_inline(value, quoted=quoted)
                    + r"\par"
                )
            output.append(r"\medskip{\color{ReviewRule}\hrule height 0.5pt}\medskip")
        output.extend([r"\endgroup"])
        return "\n".join(output)
    header = " & ".join(
        r"\textbf{" + render_inline(cell) + "}" for cell in normalized[0]
    ) + r" \\"
    font_size = r"\small" if columns >= 4 else r"\normalsize"
    output = [
        r"\Needspace{12\baselineskip}",
        r"\begingroup",
        font_size,
        r"\begin{longtable}{" + specification + "}",
        r"\toprule",
        header,
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        header,
        r"\midrule",
        r"\endhead",
        r"\midrule",
        rf"\multicolumn{{{columns}}}{{r}}{{\sffamily\footnotesize\color{{ReviewMuted}}Continued on next page}} \\",
        r"\endfoot",
        r"\bottomrule",
        r"\endlastfoot",
    ]
    for row in normalized[1:]:
        output.append(" & ".join(render_inline(cell) for cell in row) + r" \\")
        output.append(r"\addlinespace[0.18em]")
    output.extend([r"\end{longtable}", r"\endgroup"])
    return "\n".join(output)


def _heading_tex(
    level: int,
    title: str,
    role: str,
    *,
    reserve_space: bool = True,
    reserve_lines: int | None = None,
) -> str:
    title = title.strip()
    if role == "editing_comments":
        title = LEGACY_WRITING.sub("Editing comments", title)
        title = LEGACY_DETAILED_WRITING.sub("Detailed Editing Comments", title)
    if role == "revision_plan":
        priority = PRIORITY_HEADING.fullmatch(title)
        if priority:
            title = f"P{priority.group(1)} — {priority.group(2).strip()}"
        task = REVISION_ID.fullmatch(title)
        if task:
            title = task.group(1).strip()
    rendered = render_inline(title)
    bookmark = _tex_escape(_plain_markdown(title))
    safe_title = rf"\texorpdfstring{{{rendered}}}{{{bookmark}}}"
    if level <= 2:
        need = 14
        heading = rf"\subsection{{{safe_title}}}"
    elif level == 3:
        need = 8
        heading = rf"\subsubsection{{{safe_title}}}"
    elif level == 4:
        need = 6
        heading = rf"\paragraph{{{safe_title}}}"
    else:
        need = 5
        heading = rf"\subparagraph{{{safe_title}}}"
    if reserve_space:
        if reserve_lines is not None:
            need = reserve_lines
        return "\n".join((rf"\Needspace{{{need}\baselineskip}}", heading))
    return heading


def document_sections(markdown: str) -> list[tuple[str, str]]:
    """Split a document at its second- and third-level headings, and name each part.

    A comment is named by its finding ID, any other part by its heading.
    """
    sections: list[tuple[str, str]] = []
    for section in re.split(r"(?=^#{2,3} )", markdown, flags=re.MULTILINE):
        finding = FINDING_ID.search(section)
        heading = section.partition("\n")[0].strip("# ")
        sections.append((finding.group(1) if finding else heading, section))
    return sections


COMMENT_FIELD = re.compile(
    r"^\*\*(Issue|Relevant text|Concern(?: and suggestions)?|Suggestions|Status):?\*\*", re.IGNORECASE,
)
# About half a page.  A longer opening may break, or it could leave a page
# almost empty, and one longer than a page could not be printed at all.
KEEP_CHARACTERS = 1500


def _joined(lines: Sequence[str]) -> str:
    """Join the lines of a paragraph.  Chinese and Japanese lines meet without a space."""
    text = "\n".join(lines)
    return (join_lines(text) if has_east_asian(text) else text).replace("\n", " ")


def comment_opening(lines: Sequence[str], start: int) -> int:
    """Return the line of the Concern that ends a comment's opening, or -1.

    The opening is what a reader needs in one view: the issue, the quotation
    or note it rests on, and the start of the Concern.
    """
    size = 0
    for index in range(start, len(lines)):
        line = lines[index].strip()
        field = COMMENT_FIELD.match(line)
        if field and field.group(1).casefold().startswith("concern"):
            starts = index > start and not lines[index - 1].strip()
            return index if starts and size <= KEEP_CHARACTERS else -1
        if (field and field.group(1).casefold() in {"suggestions", "status"}) or (
            HEADING.match(line) or FENCE.match(line) or LIST_ITEM.match(line)
            or _is_table_start(lines, index)
        ):
            return -1
        size += printed_width(line)
    return -1


def markdown_to_latex(markdown: str, *, role: str = "report") -> str:
    """Convert the report's controlled Markdown grammar into safe LaTeX."""
    markdown = printable_form(markdown)
    places = {
        section.partition("\n")[0].lstrip("# ").strip(): place
        for place, section in document_sections(markdown)
    }
    clean = sanitize_markdown(markdown)
    if role == "revision_plan":
        clean = _strip_revision_workflow_paragraphs(clean)
    lines = clean.splitlines()
    output: list[str] = []
    index = 0
    after_heading = -1
    first_heading_skipped = False
    group_heading = False
    concern_at = -1

    def block_start(at: int) -> bool:
        if at >= len(lines):
            return True
        line = lines[at]
        stripped = line.strip()
        return (
            not stripped
            or HTML_ONLY_LINE.fullmatch(stripped) is not None
            or bool(HEADING.match(line))
            or bool(FENCE.match(line))
            or stripped.startswith(">")
            or bool(LIST_ITEM.match(line))
            or THEMATIC_BREAK.match(line) is not None
            or _is_table_start(lines, at)
            or stripped.startswith("$$")
            or stripped.startswith(r"\[")
        )

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped or HTML_ONLY_LINE.fullmatch(stripped):
            index += 1
            continue
        kept = index < concern_at

        fence = FENCE.match(line)
        if fence:
            marker = fence.group(1)
            code_lines: list[str] = []
            index += 1
            while index < len(lines) and not lines[index].lstrip().startswith(marker):
                code_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            output.append(r"\begin{reviewcode}")
            for code_line in code_lines:
                output.append(_tex_code(code_line) + r"\par")
            output.append(r"\end{reviewcode}")
            continue

        heading = HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()
            if level == 1 and not first_heading_skipped:
                first_heading_skipped = True
            else:
                following = next(
                    (at for at in range(index + 1, len(lines)) if lines[at].strip()), index
                )
                reserve = 10 if role == "revision_plan" and level == 3 else None
                # A section heading reserves the space for the first comment or
                # plan item too.  A second reservation could part the two.
                in_group, group_heading = group_heading, (
                    level == 2 and lines[following].startswith("### ")
                )
                if group_heading and (end := comment_opening(lines, following + 1)) >= 0:
                    # Two headings, the frame, and three lines of the Concern
                    # take 16 lines, and a printed line holds 80 characters.
                    reserve = 16 + sum(map(printed_width, lines[following:end])) // 80
                output.append(PLACE_MARK + places.get(title, title) + "\n" + _heading_tex(
                    level, title, role, reserve_space=not in_group, reserve_lines=reserve,
                ))
                after_heading = len(output)
                if level == 3 and role != "revision_plan":
                    concern_at = comment_opening(lines, index + 1)
                    if concern_at >= 0:
                        output.append(r"\begin{reviewopening}")
                        after_heading = len(output)
            index += 1
            continue

        if stripped.startswith("$$") or stripped.startswith(r"\["):
            dollar = stripped.startswith("$$")
            opener, closer = ("$$", "$$") if dollar else (r"\[", r"\]")
            content = stripped[len(opener):]
            pieces: list[str] = []
            if content.endswith(closer) and content != closer:
                pieces.append(content[:-len(closer)])
                index += 1
            else:
                if content:
                    pieces.append(content)
                index += 1
                while index < len(lines):
                    candidate = lines[index]
                    if candidate.strip().endswith(closer):
                        pieces.append(candidate[: candidate.rfind(closer)])
                        index += 1
                        break
                    pieces.append(candidate)
                    index += 1
                else:
                    raise LatexRenderError("unterminated display-math block")
            math = _safe_math("\n".join(pieces).strip())
            output.append("\\[\n" + math + "\n\\]")
            continue

        if _is_table_start(lines, index):
            rows = [_split_table_row(lines[index])]
            index += 2
            while index < len(lines) and "|" in lines[index] and lines[index].strip():
                rows.append(_split_table_row(lines[index]))
                index += 1
            output.append(_table_tex(rows))
            continue

        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while index < len(lines) and lines[index].lstrip().startswith(">"):
                content = re.sub(r"^\s*>\s?", "", lines[index])
                quote_lines.append(PREFIX.sub("", content))
                index += 1
            quotation = _joined(quote_lines).strip()
            if (
                quotation.startswith(r"\[")
                and quotation.endswith(r"\]")
                and _can_typeset(quotation[2:-2])
            ):
                quotation = "$$" + quotation[2:-2] + "$$"
            output.extend(
                (
                    r"\begin{reviewquote}[nobreak=true]" if kept
                    else r"\Needspace{5\baselineskip}" "\n\n" r"\begin{reviewquote}",
                    render_inline(quotation, quoted=True),
                    r"\end{reviewquote}" + (r"\nobreak" if kept else ""),
                )
            )
            continue

        list_match = LIST_ITEM.match(line)
        if list_match:
            ordered = list_match.group("marker")[0].isdigit()
            environment = "enumerate" if ordered else "itemize"
            output.append(r"\begin{" + environment + "}")
            base_indent = len(list_match.group("indent").expandtabs(4))
            while index < len(lines):
                item = LIST_ITEM.match(lines[index])
                if not item:
                    break
                item_ordered = item.group("marker")[0].isdigit()
                indent = len(item.group("indent").expandtabs(4))
                if item_ordered != ordered or indent != base_indent:
                    break
                body = item.group("body").strip()
                task = TASK_ITEM.match(body)
                # A revision-plan item may run over a page, but its short
                # closing fields stay together, so that no page starts with a
                # lone ``Dependencies`` line.
                tail_field = re.match(r"^\*\*(Done when|Effort):?\*\*", body, re.IGNORECASE)
                if tail_field:
                    reserved = {"done when": 6, "effort": 3}[tail_field.group(1).casefold()]
                    output.append(rf"\Needspace{{{reserved}\baselineskip}}")
                if task:
                    checked = task.group("state").lower() == "x"
                    checkbox = r"\ReviewChecked" if checked else r"\ReviewUnchecked"
                    output.append(r"\item[" + checkbox + "] " + render_inline(task.group("body")))
                else:
                    output.append(r"\item " + render_inline(body))
                index += 1
                continuation: list[str] = []
                while index < len(lines) and lines[index].strip() and not block_start(index):
                    continuation.append(lines[index].strip())
                    index += 1
                if continuation:
                    output.append(" " + render_inline(_joined(continuation)))
            output.append(r"\end{" + environment + "}")
            continue

        if THEMATIC_BREAK.match(line):
            output.append(r"\par\medskip{\color{ReviewRule}\hrule height 0.6pt}\medskip")
            index += 1
            continue

        opening_ends = index == concern_at
        paragraph = [stripped]
        index += 1
        while index < len(lines) and not block_start(index):
            paragraph.append(lines[index].strip())
            index += 1
        paragraph_text = _joined(paragraph)
        if kept:
            output.append(render_inline(paragraph_text) + r"\par\nobreak")
            continue
        if opening_ends:
            # The first three lines of the Concern stay with the opening.
            concern_at = -1
            output.append(r"\end{reviewopening}")
            output.append(
                r"{\clubpenalties=3 10000 10000 0 " + render_inline(paragraph_text) + r"\par}"
            )
            continue
        field = COMMENT_FIELD.match(paragraph_text)
        if field:
            if field.group(1).casefold() == "status":
                # Status is interactive workflow state in Markdown and Review
                # Desk. A static PDF cannot update it, so printing Pending on
                # every comment makes the finished report look unfinished.
                continue
            need = {
                "issue": 5,
                "relevant text": 8,
                "concern": 6,
                "concern and suggestions": 9,
                "suggestions": 3,
                "status": 3,
            }[field.group(1).casefold()]
            if len(output) != after_heading:
                # The heading already reserved this space.  Reserving it again
                # here would let the page break between the two.
                output.append(rf"\Needspace{{{need}\baselineskip}}")
        output.append(render_inline(paragraph_text) + r"\par")

    if concern_at >= 0:  # An unclosed equation swallowed the rest of the document.
        output.append(r"\end{reviewopening}")
    return "\n\n".join(output).strip()


def _normalized_document_title(document: ReviewDocument) -> str:
    title = document.title.strip()
    if document.role == "editing_comments" or LEGACY_WRITING.fullmatch(title):
        return "Editing comments"
    if document.role == "revision_plan":
        return "Revision plan"
    if title.casefold() == "referee report":
        return "Referee Report"
    return title


def running_header_title(title: str, limit: int = 55) -> str:
    """Return a compact title without cutting a word in half."""
    normalized = " ".join(title.split())
    if printed_width(normalized) <= limit:
        return normalized
    start = normalized
    while printed_width(start) >= limit:
        start = start[:-1]
    # Chinese and Japanese text may be cut after any character.
    inside = rf"[^\s{UNSPACED}]"
    whole = re.sub(inside + "+$", "", start) if re.match(inside, normalized[len(start)]) else start
    marks = " ,:;-，：；、"
    return (whole.rstrip(marks) or start.rstrip(marks)) + "…"


def _add_fonts(source: str, texts: Iterable[str]) -> str:
    """Load the fonts for the text that the Latin fonts lack; other reports stay as they are."""
    if r"\Rchar{" not in source:
        return source
    source = source.replace(r"\ReviewText{}", rf"\ReviewText{{{main_script(texts)}}}")
    languages = sorted(set(re.findall(r"\\ReviewText\{(\w+)\}", source)))
    setup = EAST_ASIAN_SETUP.read_text(encoding="utf-8")
    setup += "".join(rf"\ReviewFonts{{{language}}}" + "\n" for language in languages)
    return source.replace(r"\begin{document}", setup + r"\begin{document}", 1)


def ordinary_letters(value: str) -> str:
    """Write the letters of a formula as ordinary ones, for fonts that lack them."""
    return MATH_LETTER.sub(lambda letter: unicodedata.normalize("NFKC", letter.group(0)), value)


def _mark_signs(source: str, in_text: str, in_formulas: str) -> str:
    """Let the bundled fonts print the characters that the text fonts or the math font lack.

    The font for code lacks β, for example, which a formula must keep as it is.
    """
    def mark(sign: re.Match[str]) -> str:
        character = sign.group(0)
        if MATH_LETTER.match(character) and character not in in_formulas:
            return rf"\ensuremath{{{character}}}"  # An ordinary "X" would pass for another symbol than "𝒳".
        return rf"\Rchar{{{ordinary_letters(character)}}}"

    pieces = NOT_TEXT.split(source)
    if in_text:
        pieces[::2] = [re.sub(f"[{in_text}]", mark, piece) for piece in pieces[::2]]
    if in_formulas:
        pieces[1::2] = [
            piece if piece.startswith("%") else re.sub(f"[{in_formulas}]", r"{\\text{\\Rchar{\g<0>}}}", piece)
            for piece in pieces[1::2]
        ]
    return "".join(pieces)


def build_latex_source(
    *,
    paper_title: str,
    assessment_date: date,
    documents: Sequence[ReviewDocument],
    template_path: Path = DEFAULT_TEMPLATE,
    page_size: str = "letter",
    lacking: tuple[str, str] = ("", ""),
) -> str:
    """Build a complete standalone TeX source without executing user TeX.

    *lacking* lists the characters that the text fonts of this computer lack,
    and those that its math font lacks.
    """
    if not paper_title.strip():
        raise ValueError("paper_title must be the manuscript's actual non-empty title")
    if not documents:
        raise ValueError("at least one author-facing document is required")
    if page_size not in {"letter", "a4"}:
        raise ValueError("page_size must be 'letter' or 'a4'")
    paper_title = printable_form(paper_title)
    template = template_path.read_text(encoding="utf-8")
    body: list[str] = []
    for position, document in enumerate(documents):
        if position:
            body.append(r"\clearpage")
        title = _normalized_document_title(document)
        heading = rf"\texorpdfstring{{{render_inline(title)}}}{{{_tex_escape(_plain_markdown(title))}}}"
        body.append(DOCUMENT_MARK + (document.source_name or title) + "\n" + rf"\section{{{heading}}}")
        body.append(markdown_to_latex(document.markdown, role=document.role))
    display_date = f"{assessment_date.strftime('%B')} {assessment_date.day}, {assessment_date.year}"
    header_title = running_header_title(paper_title)
    title_length = printed_width(paper_title.strip())
    if title_length <= 55:
        title_size, title_leading = "26", "32"
    elif title_length <= 100:
        title_size, title_leading = "21.5", "27.5"
    else:
        title_size, title_leading = "19", "24.5"
    values = {
        "%%PAPER_TITLE%%": render_inline(paper_title.strip()),
        "%%PDF_TITLE%%": _tex_escape(paper_title.strip()),
        "%%HEADER_TITLE%%": _by_script(header_title, _tex_escape),
        "%%ASSESSMENT_DATE%%": _tex_escape(display_date),
        "%%TITLE_FONT_SIZE%%": title_size,
        "%%TITLE_LEADING%%": title_leading,
        "%%PAGE_SIZE_OPTION%%": "letterpaper" if page_size == "letter" else "a4paper",
        "%%BODY%%": "\n\n".join(body),
    }
    for name in ("%%PAPER_TITLE%%", "%%HEADER_TITLE%%", "%%BODY%%"):
        values[name] = _mark_signs(values[name], *lacking)
    source = template
    for placeholder, value in values.items():
        if placeholder not in source:
            raise LatexRenderError(f"template is missing required placeholder {placeholder}")
        source = source.replace(placeholder, value)
    unresolved = re.findall(r"%%[A-Z_]+%%", source)
    if unresolved:
        names = ", ".join(sorted(set(unresolved)))
        raise LatexRenderError(f"template contains unresolved placeholders: {names}")
    return _add_fonts(source, [paper_title, *(document.markdown for document in documents)])


def _source_date_epoch(assessment_date: date) -> int:
    # Noon UTC preserves the visible review date in PDF viewers across the
    # ordinary range of local time zones while remaining reproducible.
    instant = datetime.combine(assessment_date, datetime_time(hour=12), tzinfo=timezone.utc)
    return int(instant.timestamp())


def _toolchains(renderer: str) -> list[_Toolchain]:
    if renderer not in SUPPORTED_RENDERERS:
        raise ValueError(f"renderer must be one of {', '.join(SUPPORTED_RENDERERS)}")
    latexmk = shutil.which("latexmk")
    lualatex = shutil.which("lualatex")
    tectonic = shutil.which("tectonic")
    selected: _Toolchain | None = None
    if renderer == "auto":
        if latexmk and lualatex:
            selected = _Toolchain("latexmk-lualatex", "LuaLaTeX", latexmk)
        elif lualatex:
            selected = _Toolchain("lualatex", "LuaLaTeX", lualatex)
        elif tectonic:
            selected = _Toolchain("tectonic", "Tectonic", tectonic)
    elif renderer == "latexmk-lualatex" and latexmk and lualatex:
        selected = _Toolchain("latexmk-lualatex", "LuaLaTeX", latexmk)
    elif renderer == "lualatex" and lualatex:
        selected = _Toolchain("lualatex", "LuaLaTeX", lualatex)
    elif renderer == "tectonic" and tectonic:
        selected = _Toolchain("tectonic", "Tectonic", tectonic)
    if renderer != "auto" and selected is None:
        raise LatexRenderError(f"requested renderer is unavailable: {renderer}")
    if selected is None:
        raise LatexRenderError("no supported TeX renderer found (latexmk/LuaLaTeX or Tectonic)")
    # A content or compilation failure is authoritative.  Do not hide it by
    # retrying the same source through a different TeX implementation.
    return [selected]


def _auto_toolchains() -> list[_Toolchain]:
    """Return all installed TeX candidates in preference order."""

    latexmk = shutil.which("latexmk")
    lualatex = shutil.which("lualatex")
    tectonic = shutil.which("tectonic")
    candidates: list[_Toolchain] = []
    if latexmk and lualatex:
        candidates.append(_Toolchain("latexmk-lualatex", "LuaLaTeX", latexmk))
    if lualatex:
        candidates.append(_Toolchain("lualatex", "LuaLaTeX", lualatex))
    if tectonic:
        candidates.append(_Toolchain("tectonic", "Tectonic", tectonic))
    return candidates


def _compiler_version(toolchain: _Toolchain) -> str:
    command = [toolchain.executable, "--version"]
    if toolchain.name == "latexmk-lualatex":
        command = [toolchain.executable, "-version"]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    line = (result.stdout or result.stderr).splitlines()
    return line[0].strip()[:180] if line else "unknown"


def _command(toolchain: _Toolchain, build_dir: Path) -> list[str]:
    if toolchain.name == "latexmk-lualatex":
        return [
            toolchain.executable,
            "-lualatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            f"-outdir={build_dir}",
            f"-auxdir={build_dir}",
            # LuaLaTeX rewrites its shared font cache now and then.  When another
            # TeX job did so, latexmk would compile again until it gives up.
            "-e", "$hash_calc_ignore_pattern{'luc'} = '^';",
            r"-pdflualatex=lualatex %O --no-shell-escape %S",
            "review.tex",
        ]
    if toolchain.name == "lualatex":
        return [
            toolchain.executable,
            "--no-shell-escape",
            "--interaction=nonstopmode",
            "--halt-on-error",
            "--file-line-error",
            f"--output-directory={build_dir}",
            "review.tex",
        ]
    return [
        toolchain.executable,
        "--untrusted",
        "--keep-logs",
        "--keep-intermediates",
        f"--outdir={build_dir}",
        "review.tex",
    ]


def _renderer_health(toolchain: _Toolchain, *, timeout: int) -> tuple[bool, str]:
    """Compile a minimal document using the real production command shape."""

    source = (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "econ-review renderer health check\n"
        "\\end{document}\n"
    )
    with tempfile.TemporaryDirectory(prefix="econ-review-renderer-health-") as temporary:
        root = Path(temporary)
        build_dir = root / "build"
        build_dir.mkdir()
        (root / "review.tex").write_text(source, encoding="utf-8", newline="\n")
        environment = os.environ.copy()
        environment.update(
            {
                "SOURCE_DATE_EPOCH": "946728000",
                "FORCE_SOURCE_DATE": "1",
                "TZ": "UTC",
                "LC_ALL": "C.UTF-8",
                "LANG": "C.UTF-8",
            }
        )
        try:
            result = subprocess.run(
                _command(toolchain, build_dir),
                cwd=root,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return False, f"timed out after {timeout}s"
        except OSError as exc:
            return False, f"could not start ({exc})"
        pdf_path = build_dir / "review.pdf"
        if result.returncode:
            return False, f"minimal compile failed ({result.returncode})"
        if not pdf_path.is_file() or not pdf_path.read_bytes().startswith(b"%PDF-"):
            return False, "minimal compile returned no valid PDF"
        return True, "healthy"


def select_healthy_renderer(*, timeout: int = 30) -> tuple[str | None, tuple[str, ...]]:
    """Select the first installed TeX backend that can actually compile.

    ``None`` tells the caller to use the built-in ReportLab renderer.  The
    compact diagnostics are suitable for provenance or a doctor command and do
    not expose compiler logs or local document content.
    """

    diagnostics: list[str] = []
    for toolchain in _auto_toolchains():
        healthy, reason = _renderer_health(toolchain, timeout=timeout)
        diagnostics.append(f"{toolchain.name}: {reason}")
        if healthy:
            return toolchain.name, tuple(diagnostics)
    if not diagnostics:
        diagnostics.append("no supported TeX renderer is installed")
    return None, tuple(diagnostics)


def _run_toolchain(
    toolchain: _Toolchain,
    *,
    root: Path,
    build_dir: Path,
    environment: Mapping[str, str],
    timeout: int,
) -> tuple[int, str, int]:
    command = _command(toolchain, build_dir)
    start = time.monotonic()
    combined: list[str] = []
    passes = 1 if toolchain.name != "lualatex" else 3
    return_code = 0
    for pass_number in range(passes):
        try:
            result = subprocess.run(
                command,
                cwd=root,
                env=dict(environment),
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            elapsed_ms = round((time.monotonic() - start) * 1000)
            captured = (exc.stdout or "") + "\n" + (exc.stderr or "")
            return 124, captured + f"\nrenderer timed out after {timeout}s", elapsed_ms
        combined.append(f"--- pass {pass_number + 1} ---\n{result.stdout}\n{result.stderr}")
        return_code = result.returncode
        if return_code:
            break
    elapsed_ms = round((time.monotonic() - start) * 1000)
    return return_code, "\n".join(combined), elapsed_ms


def _compile(
    toolchain: _Toolchain, source: str, *, root: Path, build_dir: Path, environment: Mapping[str, str], timeout: int,
) -> tuple[int, str]:
    """Compile the source in a new build folder; return the exit code and the TeX log."""
    shutil.rmtree(build_dir, ignore_errors=True)
    build_dir.mkdir(exist_ok=True)
    (root / "review.tex").write_text(source, encoding="utf-8", newline="\n")
    if r"\Rchar{" in source:
        setup = EAST_ASIAN_SETUP.read_text(encoding="utf-8")
        for font in BUNDLED_FONTS.glob("*.ttf"):
            if font.name in setup:
                # With its date, or LuaLaTeX would read the font anew for each report.
                shutil.copy2(font, root)
    return_code, command_log, _elapsed_ms = _run_toolchain(
        toolchain, root=root, build_dir=build_dir, environment=environment, timeout=timeout,
    )
    log_path = build_dir / "review.log"
    if log_path.exists():
        return return_code, log_path.read_text(encoding="utf-8", errors="replace")
    return return_code, command_log


def _place(source_lines: Sequence[str], number: int | str | None) -> str:
    """Name the document and the comment that a line of the TeX source belongs to."""
    place = ""
    for line in reversed(source_lines[:int(number or 0)]):
        if line.startswith(PLACE_MARK) and not place:
            place = ", " + line[len(PLACE_MARK):]
        elif line.startswith(DOCUMENT_MARK):
            return line[len(DOCUMENT_MARK):] + place + ": "
    return ""


def _missing_text(log_text: str, source: str) -> tuple[list[str], list[str]]:
    """Name what the PDF lacks, with the place: errors for letters, and notes for other signs."""
    lines = source.split("\n")
    places: dict[str, list[str]] = {}
    absent = [character for character, _font in MISSING_CHARACTER.findall(log_text)]
    # The Latin fonts have Hebrew letters, but TeX would print them in reversed order.
    absent += re.findall(f"[{RIGHT_TO_LEFT}]", source)
    for character in dict.fromkeys(absent):
        found = dict.fromkeys(
            _place(lines, number).removesuffix(": ") or "cover page (run.json.paper_title)"
            for number, line in enumerate(lines, start=1) if character in line and not line.startswith("%")
        )
        for place in found or ["the report"]:
            places.setdefault(place, []).append(character)
    messages = [missing_characters(place, characters) for place, characters in places.items()]
    return [error for error, _note in messages if error], [note for _error, note in messages if note]


def _log_diagnostics(
    log_text: str, *, material_overfull_pt: float, source: str = "",
) -> tuple[str, ...]:
    """List what makes the PDF unacceptable, with the place and what to change."""
    diagnostics, _notes = _missing_text(log_text, source)
    lines = source.split("\n")
    for name, patterns in (
        ("missing glyph", () if MISSING_CHARACTER.search(log_text) else MISSING_GLYPH_PATTERNS),
        ("undefined TeX object", UNDEFINED_PATTERNS),
    ):
        match = next(filter(None, (pattern.search(log_text) for pattern in patterns)), None)
        if match:
            diagnostics.append(f"{name}: " + " ".join(match.group(0).split())[:220])
    widest: dict[str, float] = {}
    for match in OVERFULL.finditer(log_text):
        points = float(match.group("points"))
        if points >= material_overfull_pt:
            place = _place(lines, match.group("line"))
            what = (
                "a line runs {:.2f}pt into the margin; shorten or split the longest formula, "
                "name, or code in it" if match.group("kind") == "h"
                else "a block is {:.2f}pt taller than the page; split it"
            )
            widest[place + what] = max(points, widest.get(place + what, 0.0))
    diagnostics.extend(
        text.replace("{:.2f}", f"{points:.2f}") for text, points in widest.items()
    )
    return tuple(diagnostics)


def _lacking(log_text: str) -> tuple[str, str]:
    """The characters that the text fonts lack, and those that the math font lacks."""
    in_text: dict[str, None] = {}
    in_formulas: dict[str, None] = {}
    for character, font in MISSING_CHARACTER.findall(log_text):
        if not is_east_asian(character):
            # A letter such as ñ is looked up in the old math font cmmi.
            (in_formulas if re.search("math|cmmi", font, re.IGNORECASE) else in_text)[character] = None
    return "".join(in_text), "".join(in_formulas)


def _page_count(pdf_bytes: bytes) -> int | None:
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        return len(PdfReader(io.BytesIO(pdf_bytes)).pages)
    except Exception:
        matches = re.findall(rb"/Type\s*/Page\b", pdf_bytes)
        return len(matches) or None


def render_review_pdf(
    *,
    paper_title: str,
    assessment_date: date,
    documents: Sequence[ReviewDocument],
    renderer: str = "auto",
    template_path: Path = DEFAULT_TEMPLATE,
    page_size: str = "letter",
    timeout: int = 180,
    material_overfull_pt: float = 3.0,
) -> RenderResult:
    """Return PDF bytes and strict render provenance; write no persistent files."""
    def build_source(lacking: tuple[str, str] = ("", "")) -> str:
        return build_latex_source(
            paper_title=paper_title,
            assessment_date=assessment_date,
            documents=documents,
            template_path=template_path,
            page_size=page_size,
            lacking=lacking,
        )

    source = build_source()
    template_hash = hashlib.sha256(template_path.read_bytes()).hexdigest()
    epoch = _source_date_epoch(assessment_date)
    attempts: list[RenderAttempt] = []
    failure_notes: list[str] = []
    with tempfile.TemporaryDirectory(prefix="econ-review-latex-") as temporary:
        root = Path(temporary)
        environment = os.environ.copy()
        environment.update(
            {
                "SOURCE_DATE_EPOCH": str(epoch),
                "FORCE_SOURCE_DATE": "1",
                "TZ": "UTC",
                "LC_ALL": "C.UTF-8",
                "LANG": "C.UTF-8",
                "max_print_line": "10000",
            }
        )
        for toolchain in _toolchains(renderer):
            build_dir = root / ("build-" + toolchain.name)
            return_code, final_log = _compile(
                toolchain, source, root=root, build_dir=build_dir, environment=environment, timeout=timeout,
            )
            if any(lacking := _lacking(final_log)):
                source = build_source(lacking)
                return_code, final_log = _compile(
                    toolchain, source, root=root, build_dir=build_dir, environment=environment, timeout=timeout,
                )
            diagnostics = _log_diagnostics(
                final_log, material_overfull_pt=material_overfull_pt, source=source,
            )
            pdf_path = build_dir / "review.pdf"
            if return_code != 0:
                if absent := MISSING_FROM_TEX.search(final_log):
                    raise LatexInstallError(
                        f"{toolchain.name}: the TeX installation has no {absent['file'] or absent['font']}; "
                        "install the TeX package that contains it"
                    )
                outcome = f"compile failed ({return_code})"
                if error := TEX_ERROR.search(final_log):
                    place = _place(source.split("\n"), error.group("line"))
                    outcome += f"\n- {place}{error.group('message').strip()[:220]}"
            elif not pdf_path.is_file():
                outcome = "compiler returned no PDF"
            elif diagnostics:
                outcome = "the PDF layout failed\n- " + "\n- ".join(diagnostics)
            else:
                pdf_bytes = pdf_path.read_bytes()
                if not pdf_bytes.startswith(b"%PDF-"):
                    outcome = "compiler output is not a PDF"
                else:
                    attempts.append(RenderAttempt(toolchain.name, 0, "accepted"))
                    source_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
                    pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()
                    _errors, notes = _missing_text(final_log, source)
                    profile = RenderProfile(
                        renderer=toolchain.name,
                        engine=toolchain.engine,
                        compiler_version=_compiler_version(toolchain),
                        page_count=_page_count(pdf_bytes),
                        page_size=page_size,
                        document_count=len(documents),
                        source_date_epoch=epoch,
                        template_sha256=template_hash,
                        latex_sha256=source_hash,
                        pdf_sha256=pdf_hash,
                        diagnostics=tuple(notes),
                        attempts=tuple(attempts),
                    )
                    summary = (
                        f"{toolchain.name} produced {profile.page_count or 'an unknown number of'} pages; "
                        + ("; ".join(notes) or "no missing glyphs, undefined controls/references, or material overfull boxes.")
                    )
                    return RenderResult(pdf_bytes, profile, summary)
            attempts.append(RenderAttempt(toolchain.name, return_code, outcome))
            failure_notes.append(f"{toolchain.name}: {outcome}")
    raise LatexRenderError("; ".join(failure_notes) or "LaTeX rendering failed")


def _load_review_documents(review_dir: Path) -> list[ReviewDocument]:
    candidates = (
        ("report.md", "Referee report", "referee_report"),
        ("editing-comments.md", "Editing comments", "editing_comments"),
        ("writing-report.md", "Editing comments", "editing_comments"),
        ("fix-plan.md", "Revision plan", "revision_plan"),
    )
    documents: list[ReviewDocument] = []
    seen_roles: set[str] = set()
    for filename, title, role in candidates:
        path = review_dir / filename
        if role in seen_roles or not path.is_file():
            continue
        documents.append(
            ReviewDocument(
                title=title,
                markdown=path.read_text(encoding="utf-8"),
                role=role,
                source_name=filename,
            )
        )
        seen_roles.add(role)
    if "referee_report" not in seen_roles:
        raise FileNotFoundError(f"missing referee report: {review_dir / 'report.md'}")
    return documents


def render_review_directory(
    review_dir: Path,
    *,
    paper_title: str | None = None,
    assessment_date: date | None = None,
    renderer: str = "auto",
    page_size: str = "letter",
    timeout: int = 180,
) -> RenderResult:
    """Render the reader-facing reports in a canonical review directory."""
    run_path = review_dir / "run.json"
    run: dict[str, object] = {}
    if run_path.is_file():
        loaded = json.loads(run_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("run.json must contain an object")
        run = loaded
    run_title = run.get("paper_title")
    resolved_title = paper_title or (run_title if isinstance(run_title, str) else None)
    if not resolved_title:
        raise ValueError("paper_title is absent; pass the manuscript's actual title explicitly")
    resolved_date = assessment_date
    if resolved_date is None:
        raw_date = run.get("assessment_date")
        if not isinstance(raw_date, str):
            raise ValueError("assessment_date is absent; pass the review date explicitly")
        resolved_date = date.fromisoformat(raw_date)
    return render_review_pdf(
        paper_title=resolved_title,
        assessment_date=resolved_date,
        documents=_load_review_documents(review_dir),
        renderer=renderer,
        page_size=page_size,
        timeout=timeout,
    )


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _parse_arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--paper-title")
    parser.add_argument("--assessment-date", type=date.fromisoformat)
    parser.add_argument("--renderer", choices=SUPPORTED_RENDERERS, default="auto")
    parser.add_argument("--page-size", choices=("letter", "a4"), default="letter")
    parser.add_argument("--profile-json", type=Path)
    parser.add_argument("--timeout", type=int, default=180)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parse_arguments(argv)
    result = render_review_directory(
        arguments.review_dir,
        paper_title=arguments.paper_title,
        assessment_date=arguments.assessment_date,
        renderer=arguments.renderer,
        page_size=arguments.page_size,
        timeout=arguments.timeout,
    )
    _atomic_write(arguments.output, result.pdf_bytes)
    if arguments.profile_json:
        profile = json.dumps(result.profile.to_dict(), indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
        _atomic_write(arguments.profile_json, profile)
    print(result.log_summary)
    return 0


if __name__ == "__main__":
    from cli_io import configure_utf8_stdio

    configure_utf8_stdio()
    raise SystemExit(main())
