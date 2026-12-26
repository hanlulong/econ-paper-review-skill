from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "econ-review" / "scripts"))

from formula_text import formula_markup, plain_text  # noqa: E402


class FormulaTests(unittest.TestCase):
    def test_a_simple_formula_becomes_running_text(self) -> None:
        for formula, printed in {
            r"\rho": "ρ", r"y_{it} = \alpha_i + \beta x_{it}+\varepsilon_{it}": "yit = αi + βxit + εit",
            r"\beta=-0.3": "β = −0.3", r"p<0.05": "p < 0.05", r"\hat{\beta}_1 \le 1.96": "β\u0302₁ ≤ 1.96".replace("₁", "1"),
            r"1{,}000": "1,000", r"1,000": "1,000", r"\kappa\in(0,1)": "κ ∈ (0,1)", r"\theta-\eta": "θ − η",
            r"f'(x)": "f′(x)", r"\text{GDP}_t": "GDPt", r"\log w_i": "log wi", r"\max_x u(x)": "maxx u(x)",
            r"i=1,\ldots,N": "i = 1, …, N", r"\{0,1\}": "{0,1}", r"\pm 2": "±2", r"5\%": "5%", r"\left(a\right)": "(a)",
            r"\Pr(D=1\mid X)": "Pr(D = 1 | X)", r"99\text{ percent}": "99 percent", r"β≤1": "β ≤ 1",
        }.items():
            with self.subTest(formula=formula):
                self.assertEqual(plain_text(formula_markup(formula) or ""), printed)

    def test_letters_and_scripts_have_their_style(self) -> None:
        sub, sup = '<sub rise="18%" size="72%">', '<super rise="36%" size="72%">'
        for formula, markup in {
            r"x_i^2": f"<i>x</i>{sub}<i>i</i></sub>{sup}2</super>", r"10^{-6}": f"10{sup}−6</super>",
            r"\mathbf{X}\boldsymbol{\beta}": "<b>X<i>β</i></b>", r"\Delta y": "Δ<i>y</i>", r"a<b": "<i>a</i> &lt; <i>b</i>",
        }.items():
            with self.subTest(formula=formula):
                self.assertEqual(formula_markup(formula), markup)

    def test_any_other_formula_is_left_as_typed(self) -> None:
        for formula in (
            r"\frac{a}{b}", r"\sum_i x_i", r"x_{i_t}", r"\sqrt{2}", r"\begin{matrix}a\end{matrix}", r"a \\ b", r"\mathcal{X}",
            r"\unknown", r"^2", r"x_", r"x_{i", r"a}", r"a & b", r"\widehat{\text{ATT}}", r"\text{$x$}", r"x % note", "", " ", r"\left.x\right|_0^{1",
            r"\left.5x\right|_0^1", r"\left(5x\right.", r"\mathsf{E}", "{" * 1000 + "x" + "}" * 1000,
        ):
            with self.subTest(formula=formula[:40]):
                self.assertIsNone(formula_markup(formula))


if __name__ == "__main__":
    unittest.main()
