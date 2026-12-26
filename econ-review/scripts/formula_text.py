#!/usr/bin/env python3
"""Write simple formulas without LaTeX, for the PDF report that ReportLab makes.

Letters, numbers, common signs, and one level of subscripts and superscripts
become the markup of a ReportLab paragraph. A formula with anything else, such
as a fraction or a matrix, is left to the caller, which prints it as typed. A
report therefore never shows a formula that differs from the one in the review.
"""

from __future__ import annotations

import html
import re
import unicodedata
from itertools import accumulate


class _NotSimple(Exception):
    """The formula has a part that running text cannot show."""


_GREEK = {
    **{
        name: unicodedata.lookup(f"GREEK SMALL LETTER {name.upper()}") for name in (
            "alpha", "beta", "gamma", "delta", "zeta", "eta", "theta", "iota", "kappa", "mu", "nu", "xi", "pi", "rho",
            "sigma", "tau", "upsilon", "chi", "psi", "omega",
        )
    },
    "lambda": "λ", "epsilon": "ϵ", "varepsilon": "ε", "phi": "ϕ", "varphi": "φ", "vartheta": "ϑ", "varsigma": "ς",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ",
    "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}
_RELATIONS = {
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "lt": "<", "gt": ">", "approx": "≈",
    "sim": "∼", "simeq": "≃", "equiv": "≡", "in": "∈", "notin": "∉", "propto": "∝", "ll": "≪", "gg": "≫",
    "subset": "⊂", "subseteq": "⊆", "to": "→", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒",
    "Leftrightarrow": "⇔", "iff": "⇔", "implies": "⇒", "mid": "|", "perp": "⊥",
}
_OPERATORS = {"times": "×", "cdot": "·", "pm": "±", "mp": "∓", "div": "÷", "cup": "∪", "cap": "∩"}
_SIGNS = {
    "infty": "∞", "partial": "∂", "nabla": "∇", "ell": "ℓ", "ldots": "…", "dots": "…", "cdots": "⋯", "prime": "′",
    "forall": "∀", "exists": "∃", "emptyset": "∅", "langle": "⟨", "rangle": "⟩", "vert": "|", "%": "%", "&": "&",
    "star": "⋆", "$": "$", "#": "#", "_": "_", "{": "{", "}": "}",
}
_FUNCTIONS = {"log", "ln", "exp", "max", "min", "sup", "inf", "Pr", "det", "dim", "arg", "sin", "cos", "tan"}
_SPACES = {",": " ", ";": " ", ":": " ", " ": " ", "!": "", "quad": "  ", "qquad": "   "}
_IGNORED = {"left", "right", "big", "Big", "bigl", "bigr", "Bigl", "Bigr", "displaystyle", "textstyle", "limits"}
_ACCENTS = {
    "hat": "\u0302", "widehat": "\u0302", "bar": "\u0304", "overline": "\u0304", "tilde": "\u0303",
    "widetilde": "\u0303", "dot": "\u0307", "ddot": "\u0308",
}
_UPRIGHT = {"text", "textrm", "textnormal", "mathrm", "operatorname"}
_BOLD, _BOLD_ITALIC = {"mathbf", "textbf"}, {"boldsymbol", "bm"}
_OPENING, _CLOSING = "([{⟨", ")]}⟩"
_TOKEN = re.compile(r"\\(?:[A-Za-z]+|.)|\s+|.", re.DOTALL)


def _tokens(formula: str) -> list[str]:
    return _TOKEN.findall(formula)


def _group(tokens: list[str], index: int) -> tuple[list[str], int]:
    """Return the argument that starts at *index*, without its braces, and the index after it."""
    while index < len(tokens) and tokens[index].isspace():
        index += 1
    if index == len(tokens) or tokens[index] in "}_^":
        raise _NotSimple
    if tokens[index] != "{":
        return [tokens[index]], index + 1
    depth, start = 0, index + 1
    for end in range(index, len(tokens)):
        depth += {"{": 1, "}": -1}.get(tokens[end], 0)
        if not depth:
            return tokens[start:end], end + 1
    raise _NotSimple


def _letter(character: str) -> str:
    """Set a variable in italics, as a formula does. A capital Greek letter stands upright."""
    escaped = html.escape(character)
    return escaped if character in "ΓΔΘΛΞΠΣΥΦΨΩ" else f"<i>{escaped}</i>"


def _words(tokens: list[str]) -> str:
    words = "".join(tokens)
    if re.search(r"[\\{}$_^&#%~]", words):
        raise _NotSimple
    return html.escape(words)


def _parts(tokens: list[str], *, inside: bool) -> str:
    """Write a formula, or with *inside* one of its subscripts and superscripts, which have no spaces."""
    written: list[str] = []
    before = ""  # What stands before a sign: "value", "sign", "open", "function", or nothing.
    index = 0

    def add(markup: str, kind: str) -> None:
        nonlocal before
        if before == "function" and kind == "value" or before == "value" and kind == "function":
            written.append(" ")
        written.append(markup)
        before = kind

    while index < len(tokens):
        token = tokens[index]
        index += 1
        name = token[1:] if token[0] == "\\" else ""
        if token.isspace() or name in _IGNORED:
            if name in {"left", "right"} and tokens[index:index + 1] == ["."]:
                raise _NotSimple  # The full stop stands for a bracket that is not printed.
            continue
        if token in "_^":
            if not before or before == "sign" or inside:
                raise _NotSimple
            script, index = _group(tokens, index)
            tag, rise = ("sub", 18) if token == "_" else ("super", 36)
            written.append(f'<{tag} rise="{rise}%" size="72%">{_parts(script, inside=True)}</{tag}>')
        elif token == "'":
            add("′", "value")
        elif token == "{":
            content, index = _group(tokens, index - 1)
            if content == [","]:  # "1{,}000"
                written.append(",")
            elif content:
                add(_parts(content, inside=inside), "value")
        elif name in _UPRIGHT | _BOLD | _BOLD_ITALIC:
            content, index = _group(tokens, index)
            if name not in _UPRIGHT and len(content) == 1 and content[0][1:] in _GREEK:
                content = [_GREEK[content[0][1:]]]
            words = _words(content)
            if name in _BOLD_ITALIC:
                words = f"<i>{words}</i>"
            add(words if name in _UPRIGHT else f"<b>{words}</b>", "value")
        elif name in _ACCENTS:
            content, index = _group(tokens, index)
            letter = "".join(_GREEK.get(part[1:], part) for part in content if not part.isspace())
            if len(letter) != 1 or not letter.isalpha():
                raise _NotSimple
            accented = unicodedata.normalize("NFC", letter + _ACCENTS[name])
            add(f"<i>{accented}</i>", "value")
        elif name in _FUNCTIONS:
            add(name, "function")
        elif name in _SPACES:
            written.append(_SPACES[name])
        elif name in _GREEK:
            add(_letter(_GREEK[name]), "value")
        elif name in _SIGNS:
            sign = _SIGNS[name]
            add(html.escape(sign), "open" if sign in _OPENING else "value")
        elif token in "=<>:" or name in _RELATIONS or token in _RELATIONS.values() and token != "|":
            sign = html.escape(_RELATIONS.get(name, token))
            written.append(sign if inside else f" {sign} ")
            before = "sign"
        elif token in "+-−*" or name in _OPERATORS or token in _OPERATORS.values():
            sign = _OPERATORS.get(name, "−" if token == "-" else token)
            # A sign between two values has a space on each side, but "−1" has none.
            written.append(f" {sign} " if before == "value" and not inside else sign)
            before = "sign"
        elif name or token in "}$&#%~\"`":
            raise _NotSimple
        elif token in ",;":
            decimals = index < len(tokens) and tokens[index].isdigit() and index > 1 and tokens[index - 2].isdigit()
            written.append(token if inside or decimals else token + " ")
            before = "sign"
        elif token in _OPENING:
            add(token, "open")
        elif token.isalpha():
            add(_letter(token), "value")
        else:  # A digit, a full stop, a closing bracket, or a sign such as "/", "|" and "!".
            add(html.escape(token), "value")
    return "".join(written)


def formula_markup(formula: str) -> str | None:
    """Return a formula as the markup of a ReportLab paragraph, or None when it is not simple."""
    tokens = _tokens(formula.strip())
    if max(accumulate(({"{": 1, "}": -1}.get(token, 0) for token in tokens), initial=0)) > 6:
        return None
    try:
        markup = _parts(tokens, inside=False)
    except _NotSimple:
        return None
    markup = re.sub(r"</i><i>|</b><b>", "", markup)
    return re.sub(r" {2,}(?=[=<>])| {4,}", " ", markup).strip() or None


def plain_text(markup: str) -> str:
    """Return the characters that a markup shows."""
    return html.unescape(re.sub(r"</?(?:i|b|sub|super)(?: [^<>]*)?>", "", markup))
