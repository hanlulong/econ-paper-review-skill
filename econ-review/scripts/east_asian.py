#!/usr/bin/env python3
"""What the scripts need to know about Chinese, Japanese, and Korean text.

Chinese and Japanese put no space between words, so a rule that counts words by
spaces, joins lines with a space, or looks for a word boundary goes wrong on
them. Korean has spaces, but attaches particles to its words and may break a
line inside one. Every such rule is here, so that the scripts agree with each
other. Text without these characters always gets the answer it got before.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from functools import lru_cache
from typing import Iterable


# Ranges for use inside a regular-expression character class.
HAN = (
    "\u2e80-\u2fdf\u3005-\u3007\u3021-\u3029\u3038-\u303b\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
    "\U00020000-\U0003ffff"
)
KANA = "\u3041-\u3096\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff\u31f0-\u31ff\uff66-\uff9f"
HANGUL = "\u1100-\u11ff\u3131-\u318e\ua960-\ua97f\uac00-\ud7ff\uffa0-\uffdc"
# Punctuation, signs, and full-width forms, each as wide as a Chinese character.
WIDE_MARKS = (
    "\u2ff0-\u3004\u3008-\u3020\u302a-\u3037\u303c-\u3040\u3097-\u309c\u30a0\u30fb\u3100-\u3130\u318f-\u31ef"
    "\u3200-\u33ff\ufe10-\ufe1f\ufe30-\ufe4f\uff01-\uff65\uffe0-\uffee"
)
UNSPACED_LETTERS = HAN + KANA
UNSPACED = UNSPACED_LETTERS + WIDE_MARKS
EAST_ASIAN = UNSPACED + HANGUL
# Scripts that read from right to left. The PDF report cannot set them.
RIGHT_TO_LEFT = "\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc"
# A letter or digit of a script that marks the limits of its words with spaces.
WORD_CHARACTER = rf"[^\W{EAST_ASIAN}]"

_EAST_ASIAN = re.compile(f"[{EAST_ASIAN}]")
_EAST_ASIAN_LETTER = re.compile(f"[{UNSPACED_LETTERS}{HANGUL}]")
_UNSPACED_LETTER = re.compile(f"[{UNSPACED_LETTERS}]")
_UNSPACED = re.compile(f"[{UNSPACED}]")
_HAN = re.compile(f"[{HAN}]")
_KANA = re.compile(f"[{KANA}]")
_HANGUL = re.compile(f"[{HANGUL}]")
_RIGHT_TO_LEFT = re.compile(f"[{RIGHT_TO_LEFT}]")
_LATIN_LETTER = re.compile("[A-Za-z\u00c0-\u024f\u0370-\u052f]")
# Curly quotation marks also belong to Latin text, so they count only around these characters.
_AFTER_UNSPACED = f"(?:(?<=[{UNSPACED}])|(?<=[{UNSPACED}][”’]))"
_BEFORE_UNSPACED = f"(?=[“‘]?[{UNSPACED}])"
# The first part looks at each space once, so that a very long run of them takes no time.
_LINE_END = r"(?:(?<![ \t])[ \t]+)?(?<!\n)\n(?!\n)[ \t]*"
_LINE_END_BETWEEN_UNSPACED = re.compile(_AFTER_UNSPACED + _LINE_END + _BEFORE_UNSPACED)


def _made_by_layout(gap: str) -> re.Pattern[str]:
    """Find each *gap* that says nothing: beside a Chinese character, and in "2011—2020" or "3~5"."""
    return re.compile(
        f"{_AFTER_UNSPACED}{gap}|{gap}{_BEFORE_UNSPACED}"
        rf"|(?<=[\d%]){gap}(?=[—~]\d)|(?<=[\d%][—~]){gap}(?=\d)"
    )


# Two full-width numbers, as in a row of a table, stay two numbers.
_SPACE_FROM_LAYOUT = _made_by_layout("(?<![０-９](?= [０-９])) ")
_LINE_END_FROM_LAYOUT = _made_by_layout(_LINE_END)

# Characters that a reader cannot tell apart, such as the radicals, the vertical
# punctuation and the compatibility forms in the text layer of some PDFs. Each
# becomes one other character, so a position in the text still holds.
SAME_GLYPH = {
    code: folded
    for first, last in ((0x2E80, 0x2FDF), (0xF900, 0xFAFF), (0xFE10, 0xFE19), (0x2F800, 0x2FA1F))
    for code in range(first, last + 1)
    if len(folded := unicodedata.normalize("NFKC", chr(code))) == 1 and folded != chr(code)
}
# Unicode gives these radicals no equal, but fonts draw each pair with one shape.
SAME_GLYPH.update(zip(
    map(ord, "⺎⺒⺓⺠⻁⻄⻅⻆⻉⻋⻑⻓⻔⻘⻙⻚⻛⻜⻝⻢⻣⻤⻥⻦⻨⻩⻪⻫⻬⻭⻮⻯⻰⻲"),
    "兀巳幺民虎西见角贝车長长门青韦页风飞食马骨鬼鱼鸟麦黄黾斉齐歯齿竜龙亀",
))
_SAME_WIDTH = {
    0x3000: " ", **{code: chr(code - 0xFEE0) for code in range(0xFF01, 0xFF5F)},
    # Half-width kana, in which "ﾃﾞ" has two characters. They become "テ" and its mark.
    **{code: unicodedata.normalize("NFKC", chr(code)) for code in range(0xFF61, 0xFFA0)},
}
_LETTER_IN_PARTS = re.compile(f"[{HANGUL}]+|[{KANA}][\u3099\u309a]")


def has_east_asian(value: str) -> bool:
    """Whether *value* holds a Chinese, Japanese, or Korean character."""
    return _EAST_ASIAN.search(value) is not None


def is_east_asian(character: str) -> bool:
    return _EAST_ASIAN.match(character) is not None


def is_unspaced_letter(character: str) -> bool:
    """Whether a character is a Chinese character or kana."""
    return _UNSPACED_LETTER.match(character) is not None


def is_right_to_left(character: str) -> bool:
    return _RIGHT_TO_LEFT.match(character) is not None


def is_unspaced(character: str) -> bool:
    """Whether a character is a Chinese character, kana, or a full-width sign."""
    return _UNSPACED.match(character) is not None


def mostly_unspaced(value: str) -> bool:
    """Whether *value* reads as Chinese or Japanese, not as other text with a few names in it."""
    unspaced = len(_UNSPACED_LETTER.findall(value))
    return unspaced > max(len(_LATIN_LETTER.findall(value)), len(_HANGUL.findall(value)))


def mostly_east_asian(value: str) -> bool:
    """Whether *value* reads as Chinese, Japanese, or Korean, as a paper with English references still does.

    One such letter says as much as two or more Latin letters.
    """
    return 2 * len(_EAST_ASIAN_LETTER.findall(value)) > len(_LATIN_LETTER.findall(value))


def mostly_right_to_left(value: str) -> bool:
    """Whether more than half of the letters are Arabic, Hebrew, or another script read from right to left."""
    return 2 * len(_RIGHT_TO_LEFT.findall(value)) > sum(map(str.isalpha, value))


# --- Comparing and searching -------------------------------------------------


def one_width(value: str) -> str:
    """Write full-width letters, digits, and signs, and half-width kana, as ordinary ones, position by position."""
    return value.translate(_SAME_WIDTH).translate(SAME_GLYPH)


def whole_letters(value: str) -> str:
    """Put Korean letters and kana together that some PDF files and file names store in parts."""
    return _LETTER_IN_PARTS.sub(lambda parts: unicodedata.normalize("NFC", parts.group(0)), value)


def running_text(value: str) -> str:
    """Put one space between words, and none beside a Chinese or Japanese character.

    For comparing two passages. A space beside such a character comes from the
    layout, so it says nothing about the words.
    """
    return _SPACE_FROM_LAYOUT.sub("", " ".join(_LINE_END_BETWEEN_UNSPACED.sub("", value).split()))


def whole_phrase(phrase: str) -> str:
    """Return a pattern that finds *phrase*, but not as a part of a longer word or number.

    An East Asian character marks no limit, so the phrase may touch one: "表1的标准误".
    """
    before = "" if is_east_asian(phrase[:1]) else f"(?<!{WORD_CHARACTER})"
    after = "" if is_east_asian(phrase[-1:]) else f"(?!{WORD_CHARACTER})"
    return before + re.escape(phrase) + after


# --- Reading a printed passage -----------------------------------------------

# The fonts of the typesetting system Founder, which many Chinese journals use,
# keep some signs under private codes, and some under GBK codes read as Unicode.
_FOUNDER_SIGNS = {
    0x1001B0: "．", 0x1001B3: "’", 0x1001BA: "…", 0x100170: "·",
    **{code: chr(code + 0x5B60) for code in range(0xA3A1, 0xA3FF)}, 0xA3AE: "。",
}
_WIDE_LATIN = "０-９Ａ-Ｚａ-ｚ"


def typeset_signs(value: str) -> str:
    """Give the signs of a Chinese journal the characters that its pages show."""
    signs = value.translate(_FOUNDER_SIGNS)
    if signs == value:
        return value
    signs = signs.replace("«", "《").replace("»", "》")
    return re.sub(f"(?<=[{_WIDE_LATIN}])[￣⁃]|[￣⁃](?=[{_WIDE_LATIN}])", "-", signs)


def join_lines(value: str) -> str:
    """Undo the line breaks of a printed passage; a blank line still ends a paragraph.

    An English passage keeps the space beside a Chinese word: "the 户口 system".
    """
    nothing = _LINE_END_FROM_LAYOUT if mostly_east_asian(value) else _LINE_END_BETWEEN_UNSPACED
    return re.sub(_LINE_END, " ", nothing.sub("", value))


def one_line(value: str) -> str:
    """Write a printed passage on one line, for display. Spaces inside its lines stay."""
    return " ".join(join_lines(value.replace("\r\n", "\n")).split())


# --- Counting ----------------------------------------------------------------


def east_asian_letters(value: str) -> int:
    """Count the Chinese characters, kana, and Hangul."""
    return len(_EAST_ASIAN_LETTER.findall(value))


def word_count(value: str) -> int:
    """Count words. Two Chinese characters or kana count as one word."""
    unspaced = len(_UNSPACED_LETTER.findall(value))
    if not unspaced:
        return len(value.split())
    others = re.sub(f"[{UNSPACED}]", " ", value).split()
    return sum(any(map(str.isalnum, word)) for word in others) + (unspaced + 1) // 2


def columns(value: str) -> int:
    """The printed width of *value* in Latin letters; an East Asian character takes two."""
    return len(value) + len(_EAST_ASIAN.findall(value))


def title_problem(title: str) -> bool:
    """Say whether *title* is too short, too long, or too mathematical for the title of a paper."""
    wide = east_asian_letters(title)
    letters = len(re.findall(r"[^\W\d_]", title)) + wide
    words = len(re.findall(r"[^\W\d_][^\s]*", title))
    if wide:
        words = max(words, word_count(title), wide // 2)
    equation_marks = sum(title.count(mark) for mark in "=<>∑∫√±×÷{}[]_")
    return (
        columns(title) < (7 if wide else 8) or len(title) > 240 or letters < 6 or words < 2
        or equation_marks > max(2, words // 2)
    )


# --- Writing sentences -------------------------------------------------------


def with_full_stop(text: str) -> str:
    """End a sentence with the full stop of its script, unless a mark of any script ends it."""
    if not text or re.search(r"[.?!。！？｡][”’\"')」』）]*$", text):
        return text
    # An English sentence may end with a long Chinese quotation or title.
    own_words = re.sub("“[^“”]*”|\"[^\"]*\"|「[^「」]*」|『[^『』]*』|《[^《》]*》", "", text) or text
    return text + ("。" if mostly_unspaced(own_words) else ".")


# --- Places in a paper -------------------------------------------------------

_NUMERALS = {name: value for value, name in enumerate("零一二三四五六七八九")} | {"〇": 0, "两": 2}
# Not the end of a longer number, such as 一百二十.
NUMBER_WORD = r"(?<![百千〇零一二三四五六七八九十])[〇零一二三四五六七八九十]{1,3}"
# Papers from Taiwan number their sections with these: "參、實證結果".
_FORMAL_NUMERALS = str.maketrans("壹貳贰參叁肆伍陸陆柒捌玖拾", "一二二三三四五六六七八九十")
FORMAL_NUMBER_WORD = f"[{''.join(map(chr, _FORMAL_NUMERALS))}]{{1,3}}"
# "Ⅳ" is one character, and common in Korean and Japanese papers.
_ROMAN_NUMERALS = {code: unicodedata.normalize("NFKC", chr(code)) for code in range(0x2160, 0x2180)}
_PLACE_NUMBER = rf"(?:[A-Za-z]?\.?(?<!\d)\d+(?:\.\d+){{0,9}}[a-z]?|[IVX]+(?![A-Za-z])|{NUMBER_WORD})"
# "3至5" and "3、4". Not a comma: "p. 1, 第3节" is a page and a section.
_PLACE_NUMBERS = (
    rf"{_PLACE_NUMBER}(?:\s*(?:[-–—~〜、と和与及및]|(?:至|到|から)第?)\s*{_PLACE_NUMBER}){{0,40}}"
)
# "图1A" is a panel, but "图1A股" is a figure on A shares.
EXHIBIT_NUMBER = rf"(?:[A-Za-z]{{0,4}}[.-]?\d+(?:[.-]\d+)*(?:[a-z]|[A-Z](?![A-Za-z股]))?|[IVX]+(?![A-Za-z])|{NUMBER_WORD})"
_EXHIBIT = rf"(?:[表图圖図]|표|그림)\s*{EXHIBIT_NUMBER}"
# What a reader writes for a place in the paper, and the English that the rest
# of the program compares. A chapter and its section are one number, "3.2".
_PLACES = [(re.compile(pattern), english) for pattern, english in (
    (rf"[第제]?\s*({_PLACE_NUMBER})\s*[章장][\s,]*[第제]?\s*({_PLACE_NUMBER})\s*(?:[-~〜]|(?:至|到|から)第?)\s*({_PLACE_NUMBER})\s*[节節절]",
     r" section \1.\2-\1.\3, section \2-\3, "),
    (rf"第?\s*({_PLACE_NUMBER})\s*章[\s,]*第?\s*({_PLACE_NUMBER})\s*[节節]", r" section \1.\2, section \2, "),
    (rf"제?\s*({_PLACE_NUMBER})\s*장[\s,]*제?\s*({_PLACE_NUMBER})\s*절", r" section \1.\2, section \2, "),
    (rf"[第제]?\s*({_PLACE_NUMBERS})\s*(?:页|頁|ページ|쪽|페이지)", r" page \1, "),
    (rf"[第제]?\s*({_PLACE_NUMBERS})\s*(?:段落|段(?![階阶])|문단|단락)", r" paragraph \1, "),
    (rf"[第제]?\s*({_PLACE_NUMBERS})\s*(?:章|[节節]|장|절)", r" section \1, "),
    (rf"第\s*({_PLACE_NUMBERS})\s*部分", r" section \1, "),
    (rf"^\s*({NUMBER_WORD}(?=、)|[IVX]+(?=\.))[、.]", r" section \1, "),
    (rf"[<〈《\[【]?\s*(?:[附付][录錄録]?|부록?)\s*(?={_EXHIBIT})", " appendix "),
    (rf"[<〈《\[【]?\s*(?<![代列发発])(?:表|표)\s*({EXHIBIT_NUMBER})\s*[>〉》\]】]?", r" table \1 "),
    (rf"[<〈《\[【]?\s*(?:[图圖図]|그림)\s*({EXHIBIT_NUMBER})\s*[>〉》\]】]?", r" figure \1 "),
    (rf"第\s*({EXHIBIT_NUMBER})\s*表", r" table \1 "),
    (rf"第\s*({EXHIBIT_NUMBER})\s*[图圖図]", r" figure \1 "),
    (rf"(?:公式|方程式?|等式|[数數]式|방정식|수식|(?<![{EAST_ASIAN}])[式식])\s*(\(?{_PLACE_NUMBER}\)?(?:-\({_PLACE_NUMBER}\))?)", r" equation \1, "),
    (rf"[第제]?\s*(\({_PLACE_NUMBER}\))\s*[式식]", r" equation \1, "),
    (rf"(?:[附付][录錄録]|補論|부록)(?:\s*({NUMBER_WORD})(?!\w))?", r" appendix \1 "),
    (r"摘要|要旨|要約|요약|초록", " abstract "),
    (r"引言|前言|[导導]论|導論|[绪緒]论|緒論|序論|はじめに|서론", " introduction "),
    (r"[结結]论|結論|[结結][语語]|おわりに|むすび|결론", " conclusion "),
)]


# "第2页至第4页" and "式（1）～（3）" become "第2至4页" and "式（1）-（3）".
_REPEATED_UNIT = re.compile(
    rf"({_PLACE_NUMBER})\s*(页|頁|ページ|쪽|페이지|段落|段|문단|단락|章|[节節]|장|절)\s*(?:[-~〜]|至|到|から|부터)\s*"
    rf"[第제]?\s*({_PLACE_NUMBER})\s*\2(?:まで|까지)?"
)
_BRACKETED_RANGE = re.compile(rf"(?<=\))\s*(?:[~〜]|至|到|から|부터)\s*(?=\({_PLACE_NUMBER}\))")


def _arabic_numeral(match: re.Match[str]) -> str:
    tens, ten, ones = match.group(0).rpartition("十")
    if not ten:
        return "".join(str(_NUMERALS[name]) for name in ones)
    return str(10 * _NUMERALS.get(tens, 1) + _NUMERALS.get(ones, 0))


def place_in_english(value: str) -> str:
    """Write the Chinese, Japanese, and Korean names of places in a paper in English.

    "第三节，第2段" becomes "section 3, paragraph 2", and "附表1" becomes "appendix
    table 1". Other text comes back unchanged.
    """
    if not has_east_asian(value):
        return value
    value = re.sub(r"(?<=\d)[‐-―−ー](?=\d)", "-", value)  # "第5—6页", "表3—1"
    value = re.sub(
        rf"{FORMAL_NUMBER_WORD}(?=、|\s*[章节節])", lambda match: match[0].translate(_FORMAL_NUMERALS),
        " ".join(one_width(value).translate(_ROMAN_NUMERALS).split()),
    )
    value = _BRACKETED_RANGE.sub("-", _REPEATED_UNIT.sub(r"\1-\3\2", value))
    for pattern, english in _PLACES:
        def write(match: re.Match[str], english: str = english) -> str:
            place = re.sub(r"[~〜]|(?:至|到|から)第?", "-", match.expand(english))
            return re.sub(NUMBER_WORD, _arabic_numeral, re.sub(r"[、と和与及및]", ",", place))

        value = pattern.sub(write, value)
    return re.sub(r"\s*,[\s,]*", ", ", " ".join(value.split())).strip(" ,")


# --- Setting type ------------------------------------------------------------

_VARIANT_MARK = re.compile("[\ufe00-\ufe0f\U000e0100-\U000e01ef]")


def printable_form(value: str) -> str:
    """Write the odd characters of some PDF text layers as the ones that fonts have.

    These are Korean letters and kana in parts, radicals in place of Chinese
    characters, and marks that only choose a variant of a character. An accent
    after a Latin letter stays as it is, because a comment may be about it.
    """
    return _VARIANT_MARK.sub("", whole_letters(value).translate(SAME_GLYPH))


def missing_characters(place: str, characters: Iterable[str]) -> tuple[str, str]:
    """Say what the PDF cannot show at one place: an error for letters, a note for other signs.

    A passage without its letters cannot be read. A text is empty when there is
    nothing to say.
    """
    letters: list[str] = []
    signs: list[str] = []
    for character in dict.fromkeys(characters):
        (letters if unicodedata.category(character).startswith("L") else signs).append(character)

    def message(missing: list[str], advice: str) -> str:
        shown = ", ".join(f"{character} (U+{ord(character):04X})" for character in missing[:5])
        more = f", and {len(missing) - 5} more" if len(missing) > 5 else ""
        return f"{place}: the PDF cannot show {shown}{more}; {advice}" if missing else ""

    advice = "quote a passage without it, and in your own sentences write it in Latin letters"
    if any(map(is_right_to_left, letters)):
        advice = "Arabic and Hebrew are not supported; " + advice
    return message(letters, advice), message(signs, "write this in words")


_SMALL_KANA = "ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶー"
# Closing marks and small kana do not start a line; opening marks do not end one.
NOT_FIRST = frozenset("，。、．；：！？）》〉」』】〕〗〙〛］｝｡｣､･”’％‰℃…‥—～〜・·々ゝゞヽヾ゛゜,.;:!?)]}%'\"\u00a0\u2060" + _SMALL_KANA)
NOT_LAST = frozenset("（《〈「『【〔〖〘〚［｛｢“‘＄￥￡([{$£¥\u00a0\u2060")


def may_break(before: str, after: str) -> bool:
    """Whether a line may end between two characters that have no space between them."""
    if not (before and after and (is_east_asian(before) or is_east_asian(after))):
        return False
    if before == after and before in "—…":
        return False
    return before not in NOT_LAST and after not in NOT_FIRST


_OPENING = frozenset("（《〈「『【〔〖〘〚［｛")
_CLOSING = frozenset("）》〉」』】〕〗〙〛］｝")
_STOPS = frozenset("，。、．；：")


def space_between(before: str, after: str) -> float:
    """The space, in ems, that a printed line adds between two characters.

    A Chinese character or kana stands a little apart from a Latin letter or a
    digit. Two full-width marks that meet lose most of the blank half between
    them. Half an em would be too much for the bundled font, which centres them.
    """
    for one, other in ((before, after), (after, before)):
        if _UNSPACED_LETTER.match(one) and re.match(WORD_CHARACTER, other):
            return 0.16
    if (after in _OPENING and before in _OPENING | _CLOSING | _STOPS) or (before in _CLOSING and after in _CLOSING | _STOPS):
        return -0.35
    return 0.0


@lru_cache(maxsize=None)
def _in_standard(character: str, codec: str) -> bool:
    try:
        character.encode(codec)
    except UnicodeEncodeError:
        return False
    return True


# The national character sets tell the languages apart. 国 is in the Chinese and
# the Japanese set and 際 in the Taiwanese and the Japanese one, so 国際 is Japanese.
_STANDARDS = {"hans": "gb2312", "hant": "big5", "ja": "shift_jis", "ko": "euc_kr"}


def _fitting(run: str) -> list[str]:
    """The languages whose character set lacks the fewest characters of a run."""
    if _KANA.search(run):
        return ["ja"]
    if _HANGUL.search(run):
        return ["ko"]
    han = _HAN.findall(run)
    lacking = {
        language: sum(not _in_standard(character, _STANDARDS[language]) for character in han)
        for language in ("hans", "hant", "ja")
    }
    return [language for language, count in lacking.items() if han and count == min(lacking.values())]


def script_of(run: str) -> str:
    """The language that a run of text shows by itself, or ``""`` when several share it.

    ``hans`` and ``hant`` are simplified and traditional Chinese.
    """
    fitting = _fitting(run)
    return fitting[0] if len(fitting) == 1 else ""


def main_script(texts: Iterable[str]) -> str:
    """The language whose letter shapes the shared Chinese characters of a report take."""
    clear: Counter[str] = Counter()
    unclear: Counter[str] = Counter()
    for text in texts:
        for run in re.findall(f"[{EAST_ASIAN}]+", text):
            fitting = _fitting(run)
            for language in fitting:
                (clear if len(fitting) == 1 else unclear)[language] += len(run)
    votes = clear or unclear
    return max(_STANDARDS, key=lambda language: votes[language])
