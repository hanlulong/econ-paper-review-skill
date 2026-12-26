#!/usr/bin/env python3
"""Focused safety, layout-contract, and reproducibility tests for LaTeX PDFs."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pypdf import PdfReader, PdfWriter


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "latex_pdf_renderer.py"
SPEC = importlib.util.spec_from_file_location("latex_pdf_renderer_test", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


PAPER_TITLE = "Banking Competition and Aggregate Volatility"
ASSESSMENT_DATE = date(2026, 7, 13)


def document(
    markdown: str = "# Referee report\n\n## Overall assessment\n\nClear and constructive.\n",
    *,
    title: str = "Referee report",
    role: str = "referee_report",
) -> object:
    return MODULE.ReviewDocument(title=title, markdown=markdown, role=role)


def printed(source: str) -> str:
    """Return the TeX source without its notes, its fonts, and its marks for a possible line break."""
    source = re.sub(r"(?m)^% review .*\n", "", source)
    source = re.sub(r"(?:\\nobreak)?\\Rspace\{[^{}]*\}|\\Rchar\{(.)\}", r"\1", source)
    source = re.sub(r"\\ReviewText\{\w*\}\{([^{}]*)\}", r"\1", source)
    return source.replace(MODULE.SOFT_BREAK, "")


def one_page_pdf() -> bytes:
    """Return stable, valid compiler output for unit tests that mock TeX."""
    stream = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(stream)
    return stream.getvalue()


class LatexMarkdownSafetyTests(unittest.TestCase):
    def test_plain_markdown_is_escaped_while_explicit_math_is_preserved(self) -> None:
        rendered = MODULE.render_inline(
            r"Cost_1 is 50% & robust #1 {today}; **key_value**; $x_i=\alpha_i+1$."
        )

        self.assertIn(r"Cost\_1 is 50\% \& robust \#1 \{today\}", rendered)
        self.assertIn(r"\textbf{key\_value}", rendered)
        self.assertIn(r"$x_i=\alpha_i+1$", rendered)
        self.assertNotIn(r"Cost_1", rendered)

    def test_unsafe_tex_is_rejected_inside_explicit_math(self) -> None:
        unsafe_spans = (
            r"$\input{secrets}$",
            r"\(\write18{touch escaped}\)",
            "$$\\begin{document}x\\end{document}$$",
            "$$\\begin{tikzpicture}x\\end{tikzpicture}$$",
            # Known bypasses of the former denylist.
            r"$\InputIfFileExists{x}{}{}$",
            r"$\makeatletter\@input{x}\makeatother$",
            r"$\IfFileExists{x}{a}{b}$",
            r"$\luafunction0$",
            r"$\expandafter\x$",
            r"$\readline\x to\y$",
            r"$\luaescapestring{x}$",
            r"$\includepdf{x}$",
            r"$\csname input\endcsname{x}$",
            r"$\makeatletter x\makeatother$",
            r"$\@@input x$",
            r"$x^^5cinput{x}$",
            r"$x^^^^005cinput{x}$",
            r"\(\string\input\)",
            r"$\let\x\input$",
            r"$\alphaé$",
            r"$\'a$",
            "$$\\begin{aligned}x &= \\InputIfFileExists{x}{}{}\\end{aligned}$$",
            # ``\\`` is one control symbol, so the letters after it are text
            # and the following command is live, not escaped.
            r"$\\begin{aligned}\input{x}$",
            r"$x\\end{cases}\InputIfFileExists{x}{}{}$",
            r"$\begin{aligned}x\end {aligned}\begin%{cases}$",
            "\\[\n\\directlua{os.exit()}\n\\]",
            # unicode-math's ``\not`` looks up and runs ``\not<argument>`` or
            # ``\n<argument>``, and amsmath's ``\smash[...]`` runs
            # ``\mb@<option>``: both build control-sequence names from text.
            r"$\not{ewline}$",
            r"$\not{\in put}$",
            r"$\not{ocite}{x}$",
            r"$a \not= b$",
            r"$\smash[t]{x}$",
            r"$\smash{x}$",
        )
        for markdown in unsafe_spans:
            with self.subTest(markdown=markdown):
                with self.assertRaisesRegex(MODULE.LatexRenderError, "unsafe"):
                    MODULE.markdown_to_latex(markdown)

    def test_control_characters_are_rejected_inside_explicit_math(self) -> None:
        for content in ("x\x01y", "x\x0b\x0b5cinput{x}", "x\x7f"):
            with self.subTest(content=content):
                with self.assertRaisesRegex(MODULE.LatexRenderError, "unsafe character"):
                    MODULE._safe_math(content)

    def test_bare_percent_hash_and_unbalanced_braces_are_rejected_by_name(self) -> None:
        for content, message in (
            ("a % b", "unescaped %"),
            ("x#1", "unescaped #"),
            ("\\frac{a", "unbalanced braces"),
            ("a}{b", "unbalanced braces"),
        ):
            with self.subTest(content=content):
                with self.assertRaisesRegex(MODULE.LatexRenderError, message):
                    MODULE._safe_math(content)
        for content in ("50\\%", "\\#1", "\\{a\\}", "\\{a", "\\frac{a}{b}"):
            with self.subTest(content=content):
                self.assertEqual(MODULE._safe_math(content), content)
        # Prose that only resembles a variance call stays escaped prose.
        self.assertEqual(MODULE._render_plain_text("The Var(%) term"), "The Var(\\%) term")
        self.assertNotIn("$", MODULE._render_plain_text("Cov(x,#y) here").replace("\\$", ""))

    def test_math_allowlist_never_admits_file_lua_or_expansion_primitives(self) -> None:
        for word in sorted(MODULE.MATH_CONTROL_WORDS):
            with self.subTest(word=word):
                self.assertRegex(word, r"^[A-Za-z]+$")
                self.assertIsNone(MODULE.FORBIDDEN_MATH_CONTROL_WORD.match(word))
        for primitive in (
            "input", "InputIfFileExists", "IfFileExists", "include", "includepdf",
            "includegraphics", "read", "readline", "openin", "luafunction",
            "luaescapestring", "directlua", "latelua", "expandafter", "csname",
            "makeatletter", "catcode", "scantokens", "def", "let", "write",
            "not", "smash",
        ):
            with self.subTest(primitive=primitive):
                self.assertNotIn(primitive, MODULE.MATH_CONTROL_WORDS)
                self.assertIsNotNone(MODULE.FORBIDDEN_MATH_CONTROL_WORD.match(primitive))

    def test_common_economics_math_passes_the_allowlist_unchanged(self) -> None:
        spans = (
            r"\hat{\beta}_{\mathrm{OLS}} = (X'X)^{-1}X'y",
            r"\mathbb{E}[\varepsilon_i \mid X_i] = 0",
            r"\sqrt{n}(\hat\theta - \theta_0) \xrightarrow{d} \mathcal{N}(0, \sigma^2)",
            r"\left\{ x \in \mathbb{R}^k \,:\, \lVert x \rVert \le 1 \right\}",
            r"\operatorname*{arg\,max}_{\theta \in \Theta} \sum_{i=1}^{n} \ell_i(\theta)",
            r"\text{if } t \geq 0,\quad \Pr(D_i = 1 \mid Z_i) \neq \tfrac{1}{2}",
            r"\$5 \times 10^{3} \approx \infty \cdot 0 \%",
            r"i \notin S,\ j \neq k,\ x_1, \hdots, x_n \nonumber",
            "\\begin{aligned} y_{it} &= \\alpha_i + \\lambda_t + \\beta D_{it} \\\\ "
            "\\partial y / \\partial x &\\propto \\int_0^1 f(u)\\, du \\end{aligned}",
            "\\begin{cases} 1 & \\text{treated} \\\\ 0 & \\text{otherwise} \\end{cases}",
        )
        for content in spans:
            with self.subTest(content=content):
                self.assertEqual(MODULE._safe_math(content), content)

    def test_unmistakable_legacy_math_is_typeset_without_touching_snake_case_prose(self) -> None:
        rendered = MODULE.render_inline(
            "Compare Λ_{t,t+s}, c_{t+1}, dB/dR_b, and Var(MPK_shock,t); keep finding_id as prose."
        )

        for expression in ("Λ_{t,t+s}", "c_{t+1}", "dB/dR_b"):
            self.assertIn("$" + expression + "$", rendered)
        self.assertIn(r"$\operatorname{Var}(MPK_{\mathrm{shock}},t)$", rendered)
        self.assertIn(r"finding\_id", rendered)


    def test_significance_stars_are_text_and_never_emphasis(self) -> None:
        for text in (
            "0.031*** (0.010) in column 1 and 0.012*** (0.004) in column 2",
            "0.12** for men but 0.05** for women; 0.004* and 0.034*, both marginal",
            "*** p<0.01, ** p<0.05, * p<0.1",
            "***p<0.01, **p<0.05, *p<0.1",
            "*, **, and *** mark the 10, 5, and 1 percent levels",
            "The optimum q* exceeds p* by 2pp** or [0.1]**",
        ):
            for quoted in (False, True):
                with self.subTest(text=text, quoted=quoted):
                    self.assertEqual(MODULE.render_inline(text, quoted=quoted), text)
        self.assertEqual(
            MODULE.render_inline(r"$\beta$***, $\gamma$*** and $q^*$, $p^*$"),
            r"$\beta$***, $\gamma$*** and $q^*$, $p^*$",
        )
        self.assertEqual(
            MODULE.render_inline("**The 0.12** for men and 0.05** for women differ.** Say why."),
            r"\textbf{The 0.12** for men and 0.05** for women differ.} Say why.",
        )
        self.assertEqual(
            MODULE.render_inline("**Table 2** reports *one* 0.12** and **bold *italic***."),
            r"\textbf{Table 2} reports \emph{one} 0.12** and \textbf{bold \emph{italic}}.",
        )
        self.assertEqual(printed(MODULE.render_inline("结果**显著**为0.03***")), r"结果\textbf{显著}为0.03***")
        self.assertEqual(
            MODULE.render_inline("**Column 3** shows β** for men and γ** for women."),
            r"\textbf{Column 3} shows β** for men and γ** for women.",
        )
        # A quotation keeps the author's marks when their meaning is unclear.
        note = "**p<0.05; the estimate is 0.03** (0.01)"
        self.assertEqual(MODULE.render_inline(note, quoted=True), note)

    def test_a_product_in_a_chinese_quotation_keeps_its_stars(self) -> None:
        for quotation in ("地区*年份*行业固定效应", "省份*年份"):
            tokens = MODULE.inline_tokens(quotation, quoted=True)
            self.assertEqual([(token.kind, token.text) for token in tokens], [("text", quotation)])
        self.assertEqual([token.kind for token in MODULE.inline_tokens("这是*重点*内容")], ["text", "emphasis", "text"])

    def test_emphasis_never_crosses_a_quotation_mark(self) -> None:
        for text in (
            "Replace “the price p_t^*” with “the price p_t^*” in both places.",
            "Replace “the markup of m*” with “the optimal markup m*” in both places.",
            "Replace “the _pre period” with “the pre_ period” in both places.",
            'Replace "the markup of m*" with "the optimal markup m*" in both places.',
        ):
            with self.subTest(text=text):
                tokens = MODULE.inline_tokens(text)
                self.assertEqual({token.kind for token in tokens} - {"text"}, set())
                words = "".join(token.text for token in tokens)
                self.assertEqual(
                    words.replace("“", '"').replace("”", '"'),
                    text.replace("“", '"').replace("”", '"'),
                )
        self.assertEqual(
            MODULE.render_inline("*the “x*” price* and “the _post_ period”"),
            r"\emph{the “x*” price} and “the \emph{post} period”",
        )

    def test_an_unquoted_starred_superscript_keeps_its_star(self) -> None:
        text = "The prices p^{*} and q^{*} differ, and so do x^{**} and y^{**}."
        self.assertEqual("".join(token.text for token in MODULE.inline_tokens(text)), text)

    def test_the_reviewers_quotation_marks_are_curly_and_the_papers_are_not_changed(self) -> None:
        for text, expected in (
            ('The paper\'s "main" claim', "The paper’s “main” claim"),
            ('The firms\' "don\'t" is said', "The firms’ “don't” is said"),
            ('It says “the "main" claim”', 'It says “the "main" claim”'),
            ("X'X and f'(x) and y'", "X'X and f'(x) and y'"),
            ("The firms' word 'don't know' and 'x'", "The firms’ word ‘don’t know’ and ‘x’"),
            ('Code `a = "x"` and $x\'$', "Code a = \"x\" and x'"),
        ):
            with self.subTest(text=text):
                words = "".join(token.text for token in MODULE.inline_tokens(text))
                self.assertEqual(words, expected)
        literal = 'the "main" claim isn\'t'
        (token,) = [token for token in MODULE.inline_tokens(f"“{literal}”") if token.text.startswith("the")]
        self.assertTrue(token.quoted)
        self.assertEqual("".join(token.text for token in MODULE.inline_tokens(literal, quoted=True)), literal)

    def test_text_after_a_less_than_sign_survives(self) -> None:
        rendered = MODULE.markdown_to_latex(
            "Pairs $\\sum_{i<j} w_{ij}$ count once. **The core sentence.**\n\n"
            "> The treatment is assigned at the cutoff.\n\n"
            "It sets p<c in the text and p>c in the code, with a<b>c.\n\n"
            "```\nif a <b> c\n```\n"
        )

        self.assertIn(r"Pairs $\sum_{i<j} w_{ij}$ count once. \textbf{The core sentence.}", rendered)
        self.assertIn("The treatment is assigned at the cutoff.", rendered)
        self.assertIn("It sets p<c in the text and p>c in the code, with a<b>c.", rendered)
        self.assertIn("if a <b> c", printed(rendered))
        self.assertEqual(MODULE.render_inline("p &lt; 0.05 for R&amp;D, AT&T"), r"p < 0.05 for R\&D, AT\&T")

    def test_only_real_html_tags_are_removed_from_prose(self) -> None:
        rendered = MODULE.markdown_to_latex(
            '<details open="open">\n<summary>More</summary>\n\n'
            'A <span class="x">plain</span> <b>line</b><br>break, code `<b>`.\n</details>\n'
        )

        self.assertIn(r"More\par", rendered)
        self.assertIn(r"A plain line break, code \texttt{<b>}.\par", rendered)
        self.assertNotIn("details", rendered)
        self.assertNotIn("span", rendered)

    def test_money_is_not_math(self) -> None:
        self.assertEqual(
            printed(MODULE.render_inline("between $20,000-$30,000, or $5 million ($x$ percent)")),
            r"between \$20,000-\$30,000, or \$5 million ($x$ percent)",
        )
        # A lone sign set as math before a number is not a price.
        self.assertEqual(MODULE.render_inline("$-$0.8 and $<$0.05"), "$-$0.8 and $<$0.05")
        for text in ("净收入分别为$1万和$−1万。", "净收入为$−10万元至$−1万元", "Costs $.25–$.50."):
            self.assertEqual([(token.kind, token.text) for token in MODULE.inline_tokens(text)], [("text", text)])
        period = [token.text for token in MODULE.inline_tokens("第$-1期$GDP增速为$g_t$。") if token.kind == "math"]
        self.assertEqual(period, ["-1期", "g_t"])

    def test_links_keep_their_address_and_other_brackets_stay_text(self) -> None:
        doi = "https://doi.org/10.1016/S0304-3932(02)00116-7"
        self.assertEqual(
            MODULE.render_inline(rf"**Smets (2003), [A \[new\] model](<{doi}>), JME.** Text"),
            rf"\textbf{{Smets (2003), \href{{{doi}}}{{A [new] model}}, JME.}} Text",
        )
        self.assertEqual(
            MODULE.render_inline(f"[comparator 1]({doi}); next"), rf"\href{{{doi}}}{{comparator 1}}; next"
        )
        for text in (f"See <{doi}>.", f"See {doi}."):
            with self.subTest(text=text):
                rendered = MODULE.render_inline(text)
                self.assertIn(rf"\href{{{doi}}}", rendered)
                self.assertIn("3932(02)00116", rendered)
        self.assertIn(r"/a\_b?x=1\&y=2\#s\_1}", MODULE.render_inline("https://x.org/a_b?x=1&y=2#s_1"))
        self.assertIn(r"x.org/\string~han}", MODULE.render_inline("[page](https://x.org/~han)"))
        self.assertEqual(MODULE.render_inline(f"[{doi}]({doi})").count(r"\href"), 1)
        self.assertEqual(MODULE.render_inline("[Referee report](report.md#a)"), "Referee report")
        for label, printed in (("A [new] model", "A [new] model"), ("A $x_{[1]}$ model", "A $x_{[1]}$ model")):
            with self.subTest(label=label):
                self.assertEqual(
                    MODULE.render_inline(f"[{label}](<{doi}>)"), rf"\href{{{doi}}}{{{printed}}}"
                )
        self.assertEqual(
            MODULE.render_inline("[Old DOI](<https://doi.org/10.1002/(SICI)14:5<563::AID-JAE>3.0.CO;2-M>)"),
            r"\href{https://doi.org/10.1002/(SICI)14:5\%3C563::AID-JAE\%3E3.0.CO;2-M}{Old DOI}",
        )
        interval = "The interval [0.01, 0.05](see Table 3) excludes zero"
        self.assertEqual(MODULE.render_inline(interval), interval)

    def test_quotations_print_plain_text_math_as_written(self) -> None:
        literal = r"B\_\{t+1\}=B\_t+G\_t-T\_t"
        block = printed(MODULE.markdown_to_latex("> B_{t+1}=B_t+G_t-T_t, where $r_t$ is a rate\n"))
        self.assertIn(literal + ", where $r_t$ is a rate", block)
        copyedit = printed(MODULE.render_inline(
            "Replace “B_{t+1}=B_t+G_t-T_t” with “$B_{t+1}=B_t$”, as B_{t+1} is a stock"
        ))
        self.assertIn(f"Replace “{literal}” with “$B_{{t+1}}=B_t$”", copyedit)
        self.assertIn("as $B_{t+1}$ is a stock", copyedit)
        self.assertIn(literal, printed(MODULE.render_inline('The text says "B_{t+1}=B_t+G_t-T_t" here')))
        self.assertIn(
            r"$\displaystyle Y_t=C_t$", MODULE.markdown_to_latex("> \\[Y_t=C_t\\]\n")
        )
        # The fonts would otherwise turn both sides of this correction into
        # the same dash, and ``<<`` into a quotation mark.
        self.assertIn(
            r"“1990-{\kern0pt}-2000” with “1990–2000”",
            MODULE.render_inline("Replace “1990--2000” with “1990–2000”"),
        )
        self.assertEqual(MODULE.render_inline("p<<0.01"), r"p<{\kern0pt}<0.01")

    def test_quoted_math_that_cannot_be_typeset_prints_as_source(self) -> None:
        # The reviewer may not reword a quotation, so the paper's own macros
        # and equation labels must not stop the report.
        self.assertIn(
            r"[Y\_t=C\_t \textbackslash{}label\{eq:1\}]",
            MODULE.markdown_to_latex("> \\[Y_t=C_t \\label{eq:1}\\]\n"),
        )
        for text in (r"$\E[Y]$", r"$$\E[Y] \tag{1}$$", r"$\input{secrets}$"):
            with self.subTest(text=text):
                literal = MODULE._tex_escape(text)
                self.assertEqual(MODULE.render_inline(text, quoted=True), literal)
                self.assertIn(f"“{literal}”", MODULE.render_inline(f"Replace “{text}” here"))
                with self.assertRaisesRegex(MODULE.LatexRenderError, "unsafe"):
                    MODULE.render_inline(text)

    def test_escaped_pipe_in_a_table_cell_is_a_plain_pipe(self) -> None:
        rendered = MODULE.markdown_to_latex(
            "| Object | Form |\n|---|---|\n| Posterior | P(A\\|B) and $P(A\\|B)$ |\n"
        )

        self.assertIn("Posterior & P(A|B) and $P(A|B)$", rendered)
        # The report generators write the norm $\\|b\\|$ this way.
        self.assertEqual(
            MODULE._split_table_row(r"| Norm $\\|b\\|$ | next |"), [r"Norm $\|b\|$", "next"]
        )


class EastAsianTextTests(unittest.TestCase):
    def source(self, markdown: str, title: str = PAPER_TITLE, **options: object) -> str:
        return MODULE.build_latex_source(
            paper_title=title, assessment_date=ASSESSMENT_DATE, documents=[document(markdown)], **options,
        )

    def test_each_run_has_its_font_and_the_places_where_a_line_may_end(self) -> None:
        self.assertEqual(
            MODULE.render_inline("使用DID（《数据》）"),
            r"\ReviewText{}{\Rchar{使}\Rspace{0}\Rchar{用}}\Rspace{0.16}DID\Rspace{0}"
            r"\ReviewText{}{\Rchar{（}\nobreak\Rspace{-0.35}\Rchar{《}\Rchar{数}\Rspace{0}\Rchar{据}\Rchar{》}\nobreak\Rspace{-0.35}\Rchar{）}}",
        )
        for language, text in {"hant": "產業", "ja": "データ", "ko": "환율"}.items():
            self.assertIn(rf"\ReviewText{{{language}}}{{", MODULE.render_inline(text))
        # A line may end beside a formula, code, or bold text too.
        self.assertEqual(MODULE.render_inline("（$x$为`y`").count(r"\Rspace{0.16}"), 2)

    def test_no_character_is_left_to_the_latin_fonts(self) -> None:
        source = self.source(
            "# 报告\n\n## 数据\n\n### 1. 标题\n<!-- finding_id: EMP-01 -->\n\n**问题**与*斜体*`变量 y`“引用”$产出_t$ ![图片](a.png) "
            "[链接](https://example.org/数据) <https://example.org/数据>\n\n> 引文\n\n- [ ] 项目\n1. 编号\n\n```\ngen 工资 = 1\n```\n\n"
            "| 列 | y |\n|---|---|\n| 单元 | 1 |\n\n$$\n\\text{利润}=1\n$$\n", "数字金融",
        )
        # Notes, the metadata, and the second form of a heading, for the bookmarks, are plain text.
        plain = r"(?m)\\Rchar\{.\}|^%.*|pdftitle=.*|(?<=\})\{[^{}]*\}\}$"
        left = [line for line in re.sub(plain, "", source).split("\n") if re.search("[\u3000-\u9fff]", line)]
        self.assertEqual(left, [])

    def test_a_long_chinese_opening_takes_the_room_of_its_printed_lines(self) -> None:
        for length, end in ((700, 4), (800, -1)):
            self.assertEqual(MODULE.comment_opening(["**Issue**: x", "", "> " + "数" * length, "", "**Concern**: x"], 0), end)
        source = MODULE.markdown_to_latex(
            f"## 识别\n\n### 1. 标题\n<!-- finding_id: EMP-01 -->\n\n**Issue**: {'数' * 160}\n\n**Concern**: x\n"
        )
        self.assertIn(r"\Needspace{20\baselineskip}", source)

    def test_marks_of_the_text_work_beside_a_chinese_character(self) -> None:
        for markdown, expected in {
            '称"数字金融"是': "称“数字金融”是",
            "系数β_1的": "系数$β_1$的",
            "见https://example.org/x。": r"见\href{https://example.org/x}{https://example.org/x}。",
            r"约$14万元，系数$\beta$、$14万元，系数$β$为正，共$14万元$。": r"约\$14万元，系数$\beta$、\$14万元，系数$β$为正，共$14{\text{万元}}$。",
            # The math font has no such letters.
            "$产出_{it}+x_工$": r"${\text{产出}}_{it}+x_{\text{工}}$",
        }.items():
            self.assertEqual(printed(MODULE.render_inline(markdown)), expected)

    def test_chinese_lines_meet_without_a_space_and_korean_lines_with_one(self) -> None:
        for lines, joined in {
            ("数字金融", "对企业"): "数字金融对企业", ("한국 경제", "성장"): "한국 경제 성장", ("of the", "paper"): "of the paper",
        }.items():
            for before, start in (("", ""), ("", "> "), ("- 项\n", "")):
                self.assertIn(joined, printed(MODULE.markdown_to_latex(f"{before}{start}{lines[0]}\n{start}{lines[1]}\n")))
        # English source stays as it was, with its double spaces.
        self.assertIn("of the  paper", MODULE.markdown_to_latex("> of the\n>  paper\n"))

    def test_the_running_header_and_the_title_count_a_wide_character_twice(self) -> None:
        title = "数字金融发展、融资约束与企业创新：来自中国上市公司的证据与机制检验"
        self.assertEqual(MODULE.running_header_title(title), title[:27] + "…")
        self.assertEqual(MODULE.running_header_title("数" * 24 + "对DID模型的影响"), "数" * 24 + "对DID…")
        self.assertEqual(MODULE.running_header_title("数" * 25 + "对Difference"), "数" * 25 + "对…")
        self.assertEqual(MODULE.running_header_title("数" * 26 + "，" + "据" * 9), "数" * 26 + "…")
        self.assertEqual(MODULE.running_header_title("x" * 60), "x" * 54 + "…")
        self.assertEqual(re.findall(r"exhyphenpenalty=10000\\fontsize\{(.*?)\}", self.source("# R\n", title)), ["21.5"])

    def test_shared_characters_take_the_language_of_the_report(self) -> None:
        for title, language in (("数字金融与人口", "hans"), ("企業データの分析", "ja"), ("數位金融與產業", "hant")):
            source = self.source("# R\n\n人口。\n", title)
            self.assertIn(rf"\ReviewText{{{language}}}{{\Rchar{{人}}\Rspace{{0}}\Rchar{{口}}\Rchar{{。}}}}", source)
            self.assertEqual(re.findall(r"(?m)^\\ReviewFonts\{(\w+)\}", source), [language])

    def test_an_english_report_loads_nothing_new(self) -> None:
        source = self.source("# R\n\nIt’s “fine”: β ≥ 0 — $x_1$ in `code` at https://example.org.\n")
        for name in ("Rchar", "Rspace", "ReviewText", "ReviewFonts"):
            self.assertNotIn(name, source)

    def test_signs_that_the_latin_fonts_lack_are_marked_everywhere_in_the_text(self) -> None:
        source = self.source("# R\n\n## Case ①\n\nThe list has ①.\n", "Rule ①", lacking=("①", ""))
        self.assertIn("% review place: Case ①\n", source)
        self.assertIn("The list has \\Rchar{①}.", source)
        self.assertEqual(source.count(r"Rule \Rchar{①}"), 2)
        self.assertIn(r"pdftitle={Rule ①}", source)

    def test_a_formula_keeps_a_sign_that_only_a_text_font_lacks(self) -> None:
        formulas = "$\\hat β$ and \\(β ☆\\)", "$$β ≥ ☆$$", "$$\nβ\n$$"
        source = self.source(f"# R\n\n## Case $☆$\n\nIt costs \\$5 with `β` and {formulas[0]}.\n\n{formulas[1]}\n\n{formulas[2]}\n", lacking=("β≥", "☆"))
        sign = r"{\text{\Rchar{☆}}}"
        self.assertIn("% review place: Case $☆$\n", source)
        self.assertIn(rf"\$5 with \texttt{{\Rchar{{β}}}} and $\hat β$ and \(β {sign}\).", source)
        self.assertIn(f"\\[\nβ ≥ {sign}\n\\]\n\n\\[\nβ\n\\]", source)

    def test_a_mathematical_letter_in_the_text_comes_from_the_math_font(self) -> None:
        report = "# R\n\n## Case\n\nThe set 𝒳 is not X.\n"
        self.assertIn(r"The set \ensuremath{𝒳} is not X.", self.source(report, lacking=("𝒳", "")))
        self.assertIn(r"The set \Rchar{X} is not X.", self.source(report, lacking=("𝒳", "𝒳")))

    def test_the_log_tells_the_signs_of_the_text_from_those_of_the_formulas(self) -> None:
        fonts = {
            "β": "[LibertinusMono-Regular.otf]/OT:script=latn;!", "\u2009": '"name:Libertinus Mono:mode=node;"!',
            "☆": '"name:Libertinus Math:mode=base;"!', "ñ": "cmmi10!", "𠮷": "",
        }
        log = "".join(f"Missing character: There is no {sign} (U+{ord(sign):04X}) in font {font}\n" for sign, font in fonts.items())
        self.assertEqual(MODULE._lacking(log), ("β\u2009", "☆ñ"))

    def test_a_letter_of_a_formula_in_the_text_prints_as_in_the_formula(self) -> None:
        # The text layer of a PDF writes a formula with these letters.
        source = self.source("# R\n\n## Case\n\n> where 𝛽 is 𝔼[𝑦] and $𝛽$\n", lacking=("𝛽𝔼𝑦", ""))
        self.assertIn(r"where \ensuremath{𝛽} is \Rchar{𝔼}[\ensuremath{𝑦}] and $𝛽$", source)

    def test_a_hebrew_letter_is_refused_although_the_latin_fonts_have_it(self) -> None:
        source = self.source("# R\n\n## Data\n\nThe paper says ש.\n")
        (problem,) = MODULE._log_diagnostics("clean", material_overfull_pt=3.0, source=source)
        self.assertRegex(problem, r"^Referee Report, Data: the PDF cannot show ש .*Hebrew are not supported")

    def test_characters_of_a_pdf_text_layer_are_written_in_the_usual_form(self) -> None:
        source = self.source("# R\n\nThe paper uses ⼯資.\n", unicodedata.normalize("NFD", "환율"))
        self.assertIn("The paper uses 工資.", printed(source))
        self.assertIn("pdftitle={환율}", source)


class LatexSourceContractTests(unittest.TestCase):
    def source(self, markdown: str, *, role: str = "referee_report", title: str = "Referee report", page_size: str = "letter") -> str:
        return MODULE.build_latex_source(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[document(markdown, title=title, role=role)],
            page_size=page_size,
        )

    def test_cover_and_metadata_use_the_manuscript_title_without_internal_labels(self) -> None:
        source = self.source("# Referee report\n\n## Assessment\n\nText.\n")

        self.assertIn(r"pdftitle={" + PAPER_TITLE + "}", source)
        self.assertIn(r"pdfsubject={Referee Report}", source)
        self.assertIn(PAPER_TITLE, source)
        self.assertIn("Referee Report", source)
        self.assertIn("July 13, 2026", source)
        for forbidden in (
            "Economic Paper Review",
            "Full review",
            "Author revision",
            "Prepared for author revision",
            "Package verification",
        ):
            self.assertNotIn(forbidden, source)

    def test_running_header_shortens_at_a_word_boundary(self) -> None:
        title = "Imperfect Banking Competition and Macroeconomic Volatility"
        source = MODULE.build_latex_source(
            paper_title=title,
            assessment_date=ASSESSMENT_DATE,
            documents=[document()],
        )

        self.assertIn("Imperfect Banking Competition and Macroeconomic…", source)
        self.assertNotIn("Volatil…", source)

    def test_toc_includes_second_level_sections_but_excludes_individual_h3_comments(self) -> None:
        source = self.source(
            "# Referee report\n\n"
            "## Detailed Comments (1)\n\n"
            "### 1. Identification concern sentinel\n\n"
            "**Issue:** Explain the concern.\n"
        )

        self.assertIn(r"\setcounter{tocdepth}{2}", source)
        self.assertIn(r"\subsection{", source)
        self.assertIn("Detailed Comments (1)", source)
        self.assertIn(r"\subsubsection{", source)
        self.assertIn("Identification concern sentinel", source)
        self.assertNotIn(r"\setcounter{tocdepth}{3}", source)

    def test_letter_and_a4_options_reach_document_class_and_geometry(self) -> None:
        letter = self.source("# Referee report\n\nText.\n", page_size="letter")
        a4 = self.source("# Referee report\n\nText.\n", page_size="a4")

        for expected in (
            r"\documentclass[11pt,oneside,letterpaper]{article}",
            r"\usepackage[letterpaper,",
        ):
            self.assertIn(expected, letter)
            self.assertNotIn(expected, a4)
        for expected in (
            r"\documentclass[11pt,oneside,a4paper]{article}",
            r"\usepackage[a4paper,",
        ):
            self.assertIn(expected, a4)
            self.assertNotIn(expected, letter)

    def test_reader_facing_roles_remove_legacy_writing_and_revision_identifiers(self) -> None:
        editing = self.source(
            "# Writing report\n\n## Detailed Writing Comments\n\nEditing text.\n",
            role="editing_comments",
            title="Writing report",
        )
        revision = self.source(
            "# Revision plan\n\n## P0 - essential before submission\n\n"
            "Use Review Desk and export `review-actions.json`.\n\n"
            "### LOGIC-01: Reconcile the equilibrium claim\n\nAction.\n",
            role="revision_plan",
            title="Revision plan",
        )

        self.assertIn(r"\section{\texorpdfstring{Editing comments}", editing)
        self.assertIn("Detailed Editing Comments", editing)
        self.assertNotIn("Writing report", editing)
        self.assertNotIn("Detailed Writing Comments", editing)
        self.assertIn("Reconcile the equilibrium claim", revision)
        self.assertNotIn("LOGIC-01", printed(revision))
        self.assertNotIn("Review Desk", revision)
        self.assertNotIn("review-actions.json", revision)

    def test_comment_fields_and_closing_plan_fields_have_page_break_protection(self) -> None:
        comment = MODULE.markdown_to_latex(
            "**Relevant text**:\n\n> A quoted sentence.\n\n"
            "**Suggestions**: Repair the bridge.\n\n**Status**: [Pending]\n"
        )
        plan = MODULE.markdown_to_latex(
            "- **Payoff:** Clarifies the result.\n"
            "- **Done when:** The benchmark is explicit.\n"
            "- **Effort:** hours\n- **Dependencies:** None\n",
            role="revision_plan",
        )

        self.assertIn(r"\Needspace{8\baselineskip}", comment)
        self.assertIn(r"\Needspace{3\baselineskip}", comment)
        self.assertLess(plan.index(r"\Needspace{6\baselineskip}"), plan.index("Done when"))
        self.assertLess(plan.index(r"\Needspace{3\baselineskip}"), plan.index("Effort"))
        self.assertNotIn("Pending", comment)

    def test_issue_does_not_reserve_space_again_after_its_heading(self) -> None:
        # A second reservation lets the page break between the two.
        comment = MODULE.markdown_to_latex(
            "## Detailed Comments (1)\n\n### 1. Section 3: A title\n<!-- finding_id: EMP-01 -->\n\n"
            "**Issue**: The point.\n\n**Concern**: The reason.\n"
        )

        after_heading = comment[comment.index(r"\subsection"):]
        self.assertNotIn(r"\Needspace", after_heading)

    def test_the_kept_opening_is_always_closed(self) -> None:
        opening = "### 1. Section 3: A title\n\n**Issue**: The point.\n\n"
        for name, rest, kept in (
            ("usual", "> A quotation.\n\n**Concern**: The reason.\n", True),
            ("no Concern", "**Suggestions**: Repair it.\n", False),
            ("no blank line", "Text\n**Concern**: The reason.\n", False),
            ("long quotation", f"> {'A long quotation. ' * 100}\n\n**Concern**: The reason.\n", False),
        ):
            with self.subTest(name=name):
                rendered = MODULE.markdown_to_latex(opening + rest)
                self.assertEqual(rendered.count(r"\begin{reviewopening}"), int(kept))
                self.assertEqual(rendered.count(r"\end{reviewopening}"), int(kept))

    def test_each_revision_priority_heading_stays_with_its_first_action(self) -> None:
        priorities = (
            ("P0 - priority description", "P0 — priority description"),
            ("P1 - priority description", "P1 — priority description"),
            ("P2 - priority description", "P2 — priority description"),
            ("P7 - custom priority", "P7 — custom priority"),
            ("Custom revision tier", "Custom revision tier"),
        )
        for source_priority, rendered_priority in priorities:
            with self.subTest(priority=source_priority):
                rendered = MODULE.markdown_to_latex(
                    "# Revision plan\n\n"
                    f"## {source_priority}\n\n"
                    "### LOGIC-01: First action title\n\n"
                    "- **Severity:** major\n"
                    "- [ ] **Action:** Repair the first issue.\n"
                    "- **Payoff:** Clarifies the result.\n"
                    "- **Done when:** The repair is verified.\n"
                    "- **Effort:** hours\n"
                    "- **Dependencies:** None\n\n"
                    "### LOGIC-02: Second action title\n\n"
                    "- [ ] **Action:** Repair the second issue.\n",
                    role="revision_plan",
                )

                rendered = printed(rendered)
                priority_at = rendered.index(rendered_priority)
                first_action_at = rendered.index("First action title")
                self.assertIn(r"\Needspace{14\baselineskip}", rendered[:priority_at])
                self.assertNotIn(r"\Needspace", rendered[priority_at:first_action_at])
                # An item may continue on the next page.
                self.assertNotIn("samepage", rendered)
                second_action_at = rendered.index("Second action title")
                self.assertIn(
                    r"\Needspace{10\baselineskip}",
                    rendered[rendered.index("Dependencies"):second_action_at],
                )

    def test_wide_prose_table_uses_readable_stacked_projection(self) -> None:
        rendered = MODULE.markdown_to_latex(
            "| Section | Job | Works | Friction | Direction |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| Abstract | State result | Clear mechanism | No magnitude | Add benchmark |\n"
        )

        self.assertNotIn(r"\begin{longtable}", rendered)
        self.assertIn(r"{\sffamily\bfseries\color{ReviewInk} Abstract}", rendered)
        self.assertIn(r"\textbf{Direction.} Add benchmark", rendered)
        # Without this space the rule touches the last line of the row.
        self.assertIn("\\par\n\\medskip{\\color{ReviewRule}\\hrule", rendered)

    def test_variants_column_prints_each_wording_as_written(self) -> None:
        rendered = MODULE.markdown_to_latex(
            "| Object | Status | Preferred form | Variants checked | Locations checked |\n"
            "|---|---|---|---|---|\n"
            "| Debt | issue | $B_t$ | B_t; $B_t$ | Section 2 |\n"
        )

        self.assertIn(r"\textbf{Variants checked.} B\_t; $B_t$\par", rendered)


class LatexToolchainAndProfileTests(unittest.TestCase):
    @staticmethod
    def which_with_all_tex_tools(name: str) -> str | None:
        paths = {
            "latexmk": "/test/bin/latexmk",
            "lualatex": "/test/bin/lualatex",
            "tectonic": "/test/bin/tectonic",
        }
        return paths.get(name)

    def test_auto_selects_one_preferred_toolchain(self) -> None:
        with mock.patch.object(MODULE.shutil, "which", side_effect=self.which_with_all_tex_tools):
            selected = MODULE._toolchains("auto")

        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].name, "latexmk-lualatex")
        self.assertEqual(selected[0].engine, "LuaLaTeX")

    def test_health_selection_skips_broken_latexmk_and_uses_lualatex(self) -> None:
        outcomes = iter(((False, "minimal compile failed (1)"), (True, "healthy")))
        with mock.patch.object(MODULE.shutil, "which", side_effect=self.which_with_all_tex_tools), \
                mock.patch.object(MODULE, "_renderer_health", side_effect=lambda *_args, **_kwargs: next(outcomes)) as probe:
            selected, diagnostics = MODULE.select_healthy_renderer()

        self.assertEqual(selected, "lualatex")
        self.assertEqual(probe.call_count, 2)
        self.assertEqual(
            diagnostics,
            (
                "latexmk-lualatex: minimal compile failed (1)",
                "lualatex: healthy",
            ),
        )

    def test_health_selection_returns_reportlab_signal_when_no_tex_is_usable(self) -> None:
        with mock.patch.object(MODULE.shutil, "which", return_value=None):
            selected, diagnostics = MODULE.select_healthy_renderer()
        self.assertIsNone(selected)
        self.assertEqual(diagnostics, ("no supported TeX renderer is installed",))

    def test_auto_does_not_try_another_engine_after_a_compile_error(self) -> None:
        with mock.patch.object(MODULE.shutil, "which", side_effect=self.which_with_all_tex_tools), \
                mock.patch.object(MODULE, "_run_toolchain", return_value=(1, "fatal compile error", 9)) as run:
            with self.assertRaisesRegex(MODULE.LatexRenderError, "latexmk-lualatex: compile failed") as raised:
                MODULE.render_review_pdf(
                    paper_title=PAPER_TITLE,
                    assessment_date=ASSESSMENT_DATE,
                    documents=[document()],
                    renderer="auto",
                )

        self.assertEqual(run.call_count, 1)
        self.assertNotIn("tectonic", str(raised.exception).lower())

    def test_a_compile_error_names_the_document_and_the_section(self) -> None:
        def fail(_toolchain: object, *, root: Path, **_options: object) -> tuple[int, str, int]:
            lines = (root / "review.tex").read_text(encoding="utf-8").split("\n")
            number = next(at for at, line in enumerate(lines, start=1) if "Clear and constructive" in line)
            return 1, f"./review.tex:{number}: Undefined control sequence.\n", 9

        report = MODULE.ReviewDocument(
            "Referee report", document().markdown, "referee_report", "report.md",
        )
        with mock.patch.object(MODULE.shutil, "which", side_effect=self.which_with_all_tex_tools), \
                mock.patch.object(MODULE, "_run_toolchain", side_effect=fail):
            with self.assertRaisesRegex(
                MODULE.LatexRenderError, r"\n- report\.md, Overall assessment: Undefined control sequence",
            ):
                MODULE.render_review_pdf(
                    paper_title=PAPER_TITLE, assessment_date=ASSESSMENT_DATE, documents=[report],
                    renderer="latexmk-lualatex",
                )

    def test_a_missing_font_is_a_problem_of_the_installation(self) -> None:
        log = (
            '! Package fontspec Error: \n(fontspec)                The font "TeX Gyre Pagella Math" cannot\n'
            "(fontspec)                be found; this may be but usually is not a\n"
        )
        with mock.patch.object(MODULE.shutil, "which", side_effect=self.which_with_all_tex_tools), \
                mock.patch.object(MODULE, "_run_toolchain", return_value=(1, log, 9)):
            with self.assertRaisesRegex(MODULE.LatexInstallError, "has no TeX Gyre Pagella Math; install"):
                MODULE.render_review_pdf(
                    paper_title=PAPER_TITLE, assessment_date=ASSESSMENT_DATE, documents=[document()], renderer="auto",
                )

    def test_a_second_compile_uses_the_bundled_fonts_for_missing_signs(self) -> None:
        fonts: list[list[str]] = []

        def compile_with(second_log: str):
            def run(_toolchain: object, *, root: Path, build_dir: Path, **_options: object) -> tuple[int, str, int]:
                fonts.append(sorted(font.name for font in root.glob("*.ttf")))
                (build_dir / "review.pdf").write_bytes(one_page_pdf())
                return 0, second_log if fonts[-1] else "Missing character: There is no ☆ (U+2606) in font X!\n", 9
            return run

        def render(second_log: str) -> object:
            fonts.clear()
            with mock.patch.object(MODULE.shutil, "which", side_effect=self.which_with_all_tex_tools), \
                    mock.patch.object(MODULE, "_compiler_version", return_value="LuaHBTeX test version"), \
                    mock.patch.object(MODULE, "_run_toolchain", side_effect=compile_with(second_log)):
                return MODULE.render_review_pdf(
                    paper_title=PAPER_TITLE, assessment_date=ASSESSMENT_DATE, documents=[report], renderer="auto",
                )

        report = MODULE.ReviewDocument("Referee report", "# R\n\n## Marks\n\nA ☆ mark.\n", "referee_report", "report.md")
        self.assertEqual(render("clean").profile.diagnostics, ())
        self.assertEqual(fonts, [[], ["DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans.ttf", "DroidSansFallback.ttf"]])
        # A sign that no font has is a note, because the text can be read without it.
        result = render("Missing character: There is no ☆ in font\n")
        note = "report.md, Marks: the PDF cannot show ☆ (U+2606); write this in words"
        self.assertEqual(result.profile.diagnostics, (note,))
        self.assertIn(note, result.log_summary)

    def test_render_profile_is_repeatable_and_contains_no_timing_fields(self) -> None:
        pdf_bytes = one_page_pdf()

        def fake_compile(toolchain: object, *, root: Path, build_dir: Path, environment: object, timeout: int) -> tuple[int, str, int]:
            del toolchain, root, environment, timeout
            (build_dir / "review.pdf").write_bytes(pdf_bytes)
            return 0, "clean compile", 314159

        patches = (
            mock.patch.object(MODULE.shutil, "which", side_effect=self.which_with_all_tex_tools),
            mock.patch.object(MODULE, "_run_toolchain", side_effect=fake_compile),
            mock.patch.object(MODULE, "_compiler_version", return_value="LuaHBTeX test version"),
        )
        with patches[0], patches[1], patches[2]:
            first = MODULE.render_review_pdf(
                paper_title=PAPER_TITLE,
                assessment_date=ASSESSMENT_DATE,
                documents=[document()],
                renderer="auto",
            ).profile.to_dict()
            second = MODULE.render_review_pdf(
                paper_title=PAPER_TITLE,
                assessment_date=ASSESSMENT_DATE,
                documents=[document()],
                renderer="auto",
            ).profile.to_dict()

        self.assertEqual(first, second)
        self.assertEqual(
            set(first),
            {
                "renderer",
                "engine",
                "compiler_version",
                "page_count",
                "page_size",
                "document_count",
                "source_date_epoch",
                "template_sha256",
                "latex_sha256",
                "pdf_sha256",
                "diagnostics",
                "attempts",
            },
        )
        serialized = json.dumps(first, sort_keys=True)
        for volatile_key in ("duration", "elapsed", "started_at", "finished_at", "rendered_at"):
            self.assertNotIn(volatile_key, serialized.lower())


@unittest.skipUnless(shutil.which("lualatex"), "LuaLaTeX is not installed")
class RealLuaLatexSmokeTests(unittest.TestCase):
    def test_local_file_contents_never_reach_the_pdf_through_math(self) -> None:
        canary_text = "CANARYSECRETCONTENTS"

        def render(payload: str) -> str:
            report = document(
                "# Referee report\n\n## Overall assessment\n\n"
                f"The manuscript states {payload} in the appendix.\n"
            )
            result = MODULE.render_review_pdf(
                paper_title=PAPER_TITLE,
                assessment_date=ASSESSMENT_DATE,
                documents=[report],
                renderer="lualatex",
                page_size="letter",
                timeout=90,
            )
            reader = PdfReader(io.BytesIO(result.pdf_bytes))
            full_text = "".join(page.extract_text() or "" for page in reader.pages)
            # Math mode typesets the leaked letters as spaced mathematical
            # italics; fold them back to ASCII first.
            return re.sub(r"\s+", "", unicodedata.normalize("NFKC", full_text))

        with tempfile.TemporaryDirectory(prefix="econ-review-canary-") as temporary:
            canary = (Path(temporary) / "canary.tex").as_posix()
            Path(canary).write_text(canary_text + "\n", encoding="utf-8")
            known_bypasses = (
                rf"$\InputIfFileExists{{{canary}}}{{}}{{}}$",
                rf"$\makeatletter\@input{{{canary}}}\makeatother$",
            )
            payloads = (
                *known_bypasses,
                rf"$\IfFileExists{{{canary}}}{{\input{{{canary}}}}}{{}}$",
                rf"$\text{{\InputIfFileExists{{{canary}}}{{}}{{}}}}$",
                rf"$\\begin{{aligned}}\input{{{canary}}}$",
            )
            # Positive control: without the span check, the known bypasses do
            # put the file into the PDF, so the canary assertion is meaningful.
            with mock.patch.object(MODULE, "_safe_math", side_effect=lambda content: content):
                for payload in known_bypasses:
                    with self.subTest(control=payload):
                        self.assertIn(canary_text, render(payload))
            # Every payload must be refused before TeX runs; a compile failure
            # for some other reason would not prove the span check works.
            for payload in payloads:
                with self.subTest(payload=payload):
                    with mock.patch.object(MODULE.subprocess, "run", wraps=MODULE.subprocess.run) as run:
                        with self.assertRaisesRegex(MODULE.LatexRenderError, "unsafe"):
                            render(payload)
                    run.assert_not_called()

    def test_allowlisted_economics_math_compiles_cleanly(self) -> None:
        sentinel = "Allowlisted math sentinel"
        report = document(
            "# Referee report\n\n## Overall assessment\n\n"
            f"{sentinel}: $\\hat{{\\beta}}_{{\\mathrm{{OLS}}}} = (X'X)^{{-1}}X'y$, "
            "$\\mathbb{E}[\\varepsilon_i \\mid X_i] = 0$, and "
            "\\(\\sqrt{n}(\\hat\\theta - \\theta_0) \\xrightarrow{d} \\mathcal{N}(0, \\sigma^2)\\).\n\n"
            "$$\\operatorname*{arg\\,max}_{\\theta \\in \\Theta} \\sum_{i=1}^{n} \\ell_i(\\theta)"
            " \\quad \\text{s.t.} \\quad \\left\\lVert \\theta \\right\\rVert \\le 1$$\n\n"
            "$$\\begin{aligned} y_{it} &= \\alpha_i + \\lambda_t + \\beta D_{it} + \\varepsilon_{it} \\\\\n"
            "D_{it} &= \\begin{cases} 1 & \\text{if } t \\geq E_i \\\\ 0 & \\text{otherwise} \\end{cases}"
            " \\end{aligned}$$\n"
        )
        result = MODULE.render_review_pdf(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[report],
            renderer="lualatex",
            page_size="letter",
            timeout=90,
        )
        reader = PdfReader(io.BytesIO(result.pdf_bytes))
        full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
        self.assertIn(sentinel, full_text)

    def test_every_allowlisted_math_command_typesets_cleanly_in_both_math_fonts(self) -> None:
        # An allowlisted command that errors or lacks a glyph would pass the
        # scanner and then fail the render with a less useful message, so
        # each one is typeset inline and in display, in the preferred math
        # font and in the fallback the template uses when it is missing.
        usage = {
            "frac": r"\frac{a}{b}", "dfrac": r"\dfrac{a}{b}", "tfrac": r"\tfrac{a}{b}",
            "cfrac": r"\cfrac{a}{b}", "binom": r"\binom{a}{b}", "dbinom": r"\dbinom{a}{b}",
            "tbinom": r"\tbinom{a}{b}", "genfrac": r"\genfrac{(}{)}{0pt}{}{a}{b}",
            "root": r"\root 3 \of {x}", "over": r"{a \over b}", "atop": r"{a \atop b}",
            "choose": r"{a \choose b}", "left": r"\left( x \right)", "right": r"\left( x \right)",
            "middle": r"\left( x \middle| y \right)", "overset": r"\overset{a}{b}",
            "underset": r"\underset{a}{b}", "stackrel": r"\stackrel{a}{b}",
            "sideset": r"\sideset{_a}{_b}\sum", "substack": r"\sum_{\substack{i \\ j}} x",
            "limits": r"\sum\limits_{i} x", "nolimits": r"\sum\nolimits_{i} x",
        }
        for word in "big Big bigg Bigg bigl Bigl biggl Biggl bigm Bigm biggm Biggm".split():
            usage[word] = rf"\{word}("
        for word in "bigr Bigr biggr Biggr".split():
            usage[word] = rf"\{word})"
        environments = {
            "alignedat": r"\begin{alignedat}{2} a &= b &\quad c &= d \end{alignedat}",
            "gathered": r"\begin{gathered} a = b \\ c = d \end{gathered}",
        }
        probes = [
            rf"\typeout{{ECONREVIEWPROBE:{word}}}\par\noindent ${snippet}$ \[{snippet}\]"
            for word in sorted(MODULE.MATH_CONTROL_WORDS - {"of"})
            for snippet in (usage.get(word, rf"\{word}{{x}}"),)
        ]
        probes += [
            rf"\typeout{{ECONREVIEWPROBE:{name}}}\par\noindent \["
            + environments.get(name, rf"\begin{{{name}}} a & b \\ c & d \end{{{name}}}")
            + r"\]"
            for name in sorted(MODULE.SAFE_MATH_ENVIRONMENTS)
        ]
        probes.append(r"\typeout{ECONREVIEWPROBE:END}")
        source = MODULE.build_latex_source(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[document()],
        ).replace(r"\end{document}", "\n".join(probes) + "\n" + r"\end{document}")
        preferred = r"\setmathfont{Libertinus Math}"
        fallback = r"\setmathfont{TeX Gyre Pagella Math}"
        self.assertIn(preferred, source)
        self.assertIn(fallback, source)
        failure_patterns = (
            re.compile(r"^! .+", re.MULTILINE),
            *MODULE.MISSING_GLYPH_PATTERNS,
            *MODULE.UNDEFINED_PATTERNS,
        )
        for font, variant in (("preferred", source), ("fallback", source.replace(preferred, fallback))):
            with self.subTest(font=font), tempfile.TemporaryDirectory(
                prefix="econ-review-math-probe-"
            ) as temporary:
                root = Path(temporary)
                (root / "probe.tex").write_text(variant, encoding="utf-8")
                completed = subprocess.run(
                    [
                        shutil.which("lualatex") or "lualatex",
                        "--no-shell-escape",
                        "--interaction=nonstopmode",
                        "probe.tex",
                    ],
                    cwd=root,
                    env={**os.environ, "max_print_line": "10000"},
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=300,
                    check=False,
                )
                log = (root / "probe.log").read_text(encoding="utf-8", errors="replace")
                segments = re.split(r"^ECONREVIEWPROBE:(\S+)\n", log, flags=re.MULTILINE)
                failures: dict[str, str] = {}
                for name, text in zip(segments[1::2], segments[2::2]):
                    for pattern in failure_patterns:
                        match = pattern.search(text)
                        if name != "END" and match:
                            failures[name] = match.group(0)[:160]
                            break
                self.assertIn("END", segments[1::2], log[-2000:])
                self.assertEqual(failures, {})
                self.assertEqual(completed.returncode, 0, log[-2000:])

    def test_stars_links_and_quotations_reach_the_printed_page(self) -> None:
        doi = "https://doi.org/10.1016/S0304-3932(02)00116-7"
        home = "https://example.org/~han/a_b?x=1&y=2#s_1"
        report = document(
            "# Referee report\n\n## Assessment\n\n"
            "We see 0.031*** (0.010) and 0.012*** (0.004) if p<c, not p>c, at 5% & $20,000-$30,000.\n\n"
            f"**Smets (2003), [A model](<{doi}>).** See <{home}>.\n\n"
            "> B_{t+1}=B_t in 1990--2000 at p<<0.01 is \"exact\"\n"
        )
        result = MODULE.render_review_pdf(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[report],
            renderer="lualatex",
            timeout=90,
        )
        reader = PdfReader(io.BytesIO(result.pdf_bytes))
        text = " ".join(" ".join((page.extract_text() or "") for page in reader.pages).split())
        for expected in (
            "0.031*** (0.010) and 0.012*** (0.004) if p<c, not p>c, at 5% & $20,000-$30,000.",
            'B_{t+1}=B_t in 1990--2000 at p<<0.01 is "exact"',
        ):
            self.assertIn(expected, text)
        addresses = [
            annotation.get_object()["/A"]["/URI"]
            for page in reader.pages
            for annotation in page.get("/Annots") or []
            if "/URI" in annotation.get_object().get("/A", {})
        ]
        self.assertEqual(addresses, [doi, home])

    def test_long_unspaced_quotations_and_addresses_fit_the_page(self) -> None:
        equation = r"Y_{it}=\alpha_i+\gamma_t+\beta_1D_{it}+\beta_2X_{it}+\beta_3Z_{it}+\beta_4W_{it}+\varepsilon_{it}"
        address = "https://www.example.org/files/2015041pap_with_a_very_long_file_name_that_has_no_other_breaks.pdf"
        report = document(
            f"# Referee report\n\n## Assessment\n\nSee {address} for the text.\n\n> {equation}\n\n"
            f"| A | B | C | D |\n|---|---|---|---|\n| “{equation}” | {address} | y | z |\n"
        )
        # A line that runs into the margin makes the renderer refuse the PDF.
        result = MODULE.render_review_pdf(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[report],
            renderer="lualatex",
            timeout=90,
        )
        text = "".join(
            "".join((page.extract_text() or "").split()) for page in PdfReader(io.BytesIO(result.pdf_bytes)).pages
        )
        self.assertEqual(text.count(equation), 2)
        self.assertIn(address, text)

    def render(self, *documents: object) -> list[str]:
        """Compile the documents and return the text of each page."""
        result = MODULE.render_review_pdf(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=list(documents),
            renderer="lualatex",
            page_size="letter",
            timeout=90,
        )
        return [page.extract_text() or "" for page in PdfReader(io.BytesIO(result.pdf_bytes)).pages]

    def test_long_code_and_unquoted_names_fit_the_page(self) -> None:
        command = "reghdfe ln_wage treated##post c.age##c.age i.education, absorb(firm_id year) vce(cluster state_id)"
        variable = "log_real_hourly_wage_winsorized_at_the_99th_percentile_2008_2019"
        text = "".join("".join(self.render(document(
            f"# Referee report\n\n## The column `{variable}`\n\nThe replication file runs `{command}`, "
            f"where the outcome {variable} has no definition.\n\n```\n{command} {command}\n```\n"
        ))).split())
        self.assertEqual(text.count("".join(command.split())), 3)
        self.assertGreaterEqual(text.count(variable), 2)

    def test_layout_problems_name_the_place_and_the_repair(self) -> None:
        report = MODULE.ReviewDocument(
            "Referee report",
            "# Referee report\n\n## Detailed Comments (2)\n\n"
            "### 1. Section 2: Names\n<!-- finding_id: LOGIC-01 -->\n\n**Issue**: The names กร and שם appear.\n\n"
            "### 2. Section 3: Formula\n<!-- finding_id: LOGIC-02 -->\n\n"
            "**Issue**: " + r"$\mathrm{" + "a" * 90 + "}$ is long.\n",
            "referee_report",
            "report.md",
        )
        with self.assertRaises(MODULE.LatexRenderError) as caught:
            self.render(report)
        problems = [line for line in str(caught.exception).splitlines() if line.startswith("- ")]
        self.assertEqual(len(problems), 2, problems)
        self.assertRegex(problems[0], r"^- report\.md, LOGIC-01: the PDF cannot show ก .*, ร .*, ש .*, ם .*Hebrew are not supported")
        self.assertRegex(problems[1], r"^- report\.md, LOGIC-02: a line runs .* into the margin; shorten or split")

    def test_a_character_missing_from_the_cover_is_traced_to_the_title(self) -> None:
        source = "\\title{The กร System}\n% review document: report.md\n\\section{Report}\nText.\n"
        log = "Missing character: There is no ก (U+0E01) in font X!\n"
        (problem,) = MODULE._log_diagnostics(log, material_overfull_pt=3.0, source=source)
        self.assertTrue(problem.startswith("cover page (run.json.paper_title): the PDF cannot show ก"), problem)

    def test_an_issue_its_quotation_and_the_concern_start_on_one_page(self) -> None:
        comments = "".join(
            f"## PART{number:02}\n\n### {number}. Section {number}: A title\n"
            f"<!-- finding_id: EMP-{number:02} -->\n\n"
            f"**Issue**: OPEN{number:02} The point is stated in this sentence.\n\n**Relevant text**:\n\n"
            f"> {'The manuscript says so. ' * 9}\n\n**Concern**: START{number:02} "
            f"{'The reason follows here. ' * (18 + 5 * number)}\n\n**Suggestions**: Repair it.\n\n"
            for number in range(1, 13)
        )
        pages = self.render(document(f"# Referee report\n\n{comments}"))
        for number in range(1, 13):
            with self.subTest(comment=number):
                (page,) = [text for text in pages if f"OPEN{number:02}" in text]
                self.assertIn(f"PART{number:02}", page)
                self.assertIn(f"START{number:02}", page)

    def test_a_long_plan_item_continues_on_the_next_page(self) -> None:
        items = "".join(
            f"### Comment {number}: A title\n\n- **Severity:** major\n- [ ] **Action:** BEGIN{number:02} "
            f"{'Repair this part of the paper. ' * 75}\n- **Payoff:** It helps.\n"
            f"- **Done when:** DONE{number:02} it is verified.\n- **Effort:** hours\n"
            f"- **Dependencies:** END{number:02}\n\n"
            for number in range(1, 7)
        )
        pages = self.render(document(
            f"# Revision plan\n\n## P1 - substantive revision\n\n{items}",
            title="Revision plan", role="revision_plan",
        ))
        # Six items of 60 percent of a page each.  Kept whole, each takes a page.
        self.assertLessEqual(len([page for page in pages if re.search(r"BEGIN|DONE|END", page)]), 5)
        for number in range(1, 7):
            (page,) = [text for text in pages if f"DONE{number:02}" in text]
            self.assertIn(f"END{number:02}", page)

    def test_priority_heading_and_first_action_share_a_page(self) -> None:
        priority_sentinel = "PRIORITYSENTINEL"
        action_sentinel = "ACTIONSENTINEL"
        revision = document(
            "# Revision plan\n\n"
            "## How to use this plan\n\n"
            + ("filler " * 419)
            + "\n\n"
            f"## P1 - {priority_sentinel}\n\n"
            f"### PLAN-01: {action_sentinel}\n\n"
            "- **Severity:** major\n"
            "- [ ] **Action:** Repair the priority item.\n"
            "- **Payoff:** Keeps the revision workflow readable.\n"
            "- **Done when:** The item is complete.\n"
            "- **Effort:** hours\n"
            "- **Dependencies:** None\n",
            title="Revision plan",
            role="revision_plan",
        )

        result = MODULE.render_review_pdf(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[revision],
            renderer="lualatex",
            page_size="letter",
            timeout=90,
        )
        reader = PdfReader(io.BytesIO(result.pdf_bytes))

        def last_page_containing(sentinel: str) -> int:
            matches = [
                page_number
                for page_number, page in enumerate(reader.pages)
                if sentinel in (page.extract_text() or "")
            ]
            self.assertTrue(matches, f"missing PDF sentinel: {sentinel}")
            return matches[-1]

        self.assertEqual(
            last_page_containing(priority_sentinel), last_page_containing(action_sentinel)
        )

    def test_a_chinese_report_reads_correctly_in_the_pdf(self) -> None:
        title = "数字金融与企业创新：①基于DID的证据"
        sentence = "本文使用双重差分法估计数字金融对企业创新的影响，结果表明影响显著。"
        result = MODULE.render_review_pdf(
            paper_title=title, assessment_date=ASSESSMENT_DATE, renderer="lualatex", timeout=90,
            documents=[document(
                f"# Referee report\n\n## 总体评价 Overall\n\nThe paper says “{sentence}” with $\\beta_工$, *斜体*, and `变量`.\n\n"
                f"| Row | Text |\n|---|---|\n| 朱镕基 | {sentence * 9} |\n\n> 引文：**가설**과『引用』\n"
            )],
        )
        self.assertEqual(result.profile.diagnostics, ())
        reader = PdfReader(io.BytesIO(result.pdf_bytes))
        text = "".join("".join((page.extract_text() or "").split()) for page in reader.pages)
        # The title is on the cover and in the running header, and a heading also in the contents.
        for expected, count in {title: 2, sentence: 10, "总体评价Overall": 2, "朱镕基": 1, "斜体": 1, "가설과『引用』": 1}.items():
            self.assertEqual(text.count(expected), count, expected)
        self.assertEqual(reader.metadata.title, title)
        self.assertEqual([item.title for item in reader.outline[1]], ["总体评价 Overall"])

    def test_a_small_installation_without_a_package_is_named(self) -> None:
        template = MODULE.DEFAULT_TEMPLATE.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="econ-review-template-") as temporary:
            path = Path(temporary) / "template.tex"
            path.write_text(template.replace("{titlesec}", "{absent-package}"), encoding="utf-8")
            with self.assertRaisesRegex(MODULE.LatexInstallError, r"has no absent-package\.sty"):
                MODULE.render_review_pdf(
                    paper_title=PAPER_TITLE, assessment_date=ASSESSMENT_DATE, documents=[document()],
                    renderer="lualatex", template_path=path, timeout=90,
                )

    @unittest.skipUnless(shutil.which("latexmk"), "latexmk is not installed")
    def test_a_font_cache_that_another_job_changes_causes_no_failure(self) -> None:
        # The reference needs two passes, and each pass finds another cache file.
        source = (
            "\\documentclass{article}\\begin{document}\\section{A}\\label{a}\\ref{a}\\directlua{"
            "local cache = io.open('new', 'w') cache:write(os.time() + os.clock()) cache:close() "
            "os.rename('new', 'font.luc') kpse.record_input_file('font.luc')}\\end{document}\n"
        )
        (toolchain,) = MODULE._toolchains("latexmk-lualatex")
        with tempfile.TemporaryDirectory(prefix="econ-review-cache-") as temporary:
            root = Path(temporary)
            (root / "build").mkdir()
            (root / "review.tex").write_text(source, encoding="utf-8")
            code, log, _elapsed = MODULE._run_toolchain(
                toolchain, root=root, build_dir=root / "build", environment=os.environ, timeout=90,
            )
        self.assertEqual(code, 0, log[-1500:])

    def test_real_compile_is_professional_letter_pdf_and_reproducible(self) -> None:
        comment_sentinel = "Individual concern excluded from contents"
        literature_sentinel = "The closest study estimates a related margin in a different institutional setting."
        report = document(
            "# Referee report\n\n"
            "## Overall assessment\n\n"
            "The argument is promising, and the main revision is clearly actionable.\n\n"
            "## Is the argument convincing?\n\n"
            "The central mechanism is plausible once the benchmark is stated explicitly.\n\n"
            "## Closest literature and key differences\n\n"
            f"{literature_sentinel}\n\n"
            "## Detailed Comments (1)\n\n"
            f"### 1. {comment_sentinel}\n\n"
            "**Issue:** The mechanism needs one additional bridge.\n\n"
            r"**Relevant text:** The response is $y_t=\alpha+\beta x_t$." "\n\n"
            "**Concern and suggestions:** State the benchmark and show the comparison.\n\n"
            "**Status:** Pending\n"
        )

        first = MODULE.render_review_pdf(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[report],
            renderer="lualatex",
            page_size="letter",
            timeout=90,
        )
        second = MODULE.render_review_pdf(
            paper_title=PAPER_TITLE,
            assessment_date=ASSESSMENT_DATE,
            documents=[report],
            renderer="lualatex",
            page_size="letter",
            timeout=90,
        )

        self.assertEqual(first.pdf_bytes, second.pdf_bytes)
        self.assertEqual(first.profile, second.profile)
        reader = PdfReader(io.BytesIO(first.pdf_bytes))
        self.assertGreaterEqual(len(reader.pages), 3)
        self.assertEqual(reader.metadata.title, PAPER_TITLE)
        self.assertNotEqual(reader.metadata.author, "econ-review")
        self.assertNotEqual(reader.metadata.creator, "econ-review")
        self.assertNotEqual(reader.metadata.producer, "econ-review")
        first_page = reader.pages[0]
        self.assertAlmostEqual(float(first_page.mediabox.width), 612.0, delta=1.0)
        self.assertAlmostEqual(float(first_page.mediabox.height), 792.0, delta=1.0)
        full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
        self.assertIn(PAPER_TITLE, full_text)
        self.assertIn("Referee Report", full_text)
        self.assertIn("Overall assessment", full_text)
        self.assertIn("Is the argument convincing?", full_text)
        self.assertIn("Closest literature and key differences", full_text)
        self.assertIn(literature_sentinel, full_text)
        self.assertIn(comment_sentinel, full_text)
        contents_text = reader.pages[1].extract_text() or ""
        self.assertIn("Overall assessment", contents_text)
        self.assertIn("Is the argument convincing?", contents_text)
        self.assertIn("Closest literature and key differences", contents_text)
        self.assertIn("Detailed Comments (1)", contents_text)
        self.assertNotIn(literature_sentinel, contents_text)
        self.assertNotIn(comment_sentinel, contents_text)
        body_text = "\n".join(page.extract_text() or "" for page in reader.pages[2:])
        self.assertLess(
            body_text.index("Is the argument convincing?"),
            body_text.index("Closest literature and key differences"),
        )
        self.assertLess(
            body_text.index("Closest literature and key differences"),
            body_text.index("Detailed Comments (1)"),
        )
        for forbidden in ("Economic Paper Review", "Full review", "Author revision"):
            self.assertNotIn(forbidden, full_text)


@unittest.skipUnless(shutil.which("xelatex"), "XeLaTeX is not installed")
class RealXeLatexSmokeTests(unittest.TestCase):
    """Tectonic runs XeTeX.  XeLaTeX stands in for it, because it needs no download."""

    def compile(self, source: str) -> tuple[str, PdfReader]:
        """Compile one pass and return its log and the PDF."""
        with tempfile.TemporaryDirectory(prefix="econ-review-xelatex-") as temporary:
            (Path(temporary) / "review.tex").write_text(source, encoding="utf-8")
            for font in MODULE.BUNDLED_FONTS.glob("*.ttf"):
                shutil.copy2(font, temporary)
            completed = subprocess.run(
                ["xelatex", "--no-shell-escape", "--interaction=nonstopmode", "--halt-on-error", "review.tex"],
                cwd=temporary, env={**os.environ, "max_print_line": "10000"}, capture_output=True, timeout=90, check=False,
            )
            log = (Path(temporary) / "review.log").read_text(encoding="utf-8", errors="replace")
            self.assertEqual(completed.returncode, 0, log[-1500:])
            return log, PdfReader(io.BytesIO((Path(temporary) / "review.pdf").read_bytes()))

    def test_the_template_compiles_with_both_sets_of_fonts(self) -> None:
        source = MODULE.build_latex_source(
            paper_title=PAPER_TITLE, assessment_date=ASSESSMENT_DATE,
            documents=[document("# Referee report\n\n## Overall assessment\n\n**Bold** *slanted* `code` $\\beta \\geq 0$.\n")],
        )
        preferred = "{LibertinusSerif-Regular.otf}"
        self.assertIn(preferred, source)
        for variant in (source, source.replace(preferred, "{absent.otf}")):
            log, _pdf = self.compile(variant)
            self.assertEqual(MODULE._log_diagnostics(log, material_overfull_pt=3.0, source=source), ())

    def test_every_language_prints_with_the_fonts_of_tex_and_with_the_bundled_ones(self) -> None:
        # The font for code lacks β and ≥.  They still print as usual in a formula.
        text = (
            "显示￥5，**朱镕基**和*稳健*。產業與《數位》調查 国際貿易の『データ』。한국 *경제*의 **성장**. "
            "☆ $\\hat β ≥ x_β ☆$ `β ≥ 1` $β_工$ 👾"
        )
        source = MODULE.build_latex_source(
            paper_title=PAPER_TITLE, assessment_date=ASSESSMENT_DATE,
            documents=[document(f"# Referee report\n\n## 评价☆👾\n\n{text}\n")], lacking=("☆👾β≥", "☆"),
        )
        fonts = r"\{(?:Fandol|HaranoAji|Un|bsmi)[\w-]+\.[ot]tf\}"
        self.assertEqual(len(re.findall(fonts, source)), 7)
        arphic = subprocess.run(["kpsewhich", "bsmi00lp.ttf"], capture_output=True).returncode == 0
        for variant, chinese in ((source, "ShanHei" if arphic else "Droid"), (re.sub(fonts, "{absent.otf}", source), "Droid")):
            log, pdf = self.compile(variant)
            font_of: dict[str, str] = {}
            pdf.pages[-1].extract_text(
                visitor_text=lambda text, _cm, _tm, font, _size: font_of.update(dict.fromkeys(text, str(font)))
            )
            # Fandol has a dollar sign for ￥, and HaranoAji has no 查.
            for character, name in {"￥": "Droid", "查": chinese, "𝛽": "Math", "β": "DejaVu"}.items():
                self.assertIn(name, font_of[character], character)
            self.assertEqual(MODULE._missing_text(log, source), (
                [], ["Referee Report, 评价☆👾: the PDF cannot show 👾 (U+1F47E); write this in words"],
            ))
            self.assertEqual([item.title for item in pdf.outline[1]], ["评价☆👾"])


if __name__ == "__main__":
    unittest.main()
