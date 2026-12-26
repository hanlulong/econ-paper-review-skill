#!/usr/bin/env python3

from __future__ import annotations

import importlib.util
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "stat_recompute.py"
SPEC = importlib.util.spec_from_file_location("stat_recompute", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class StatRecomputeTests(unittest.TestCase):
    def test_core_recomputations(self) -> None:
        output = MODULE.run({"checks": [
            {"id": "t", "type": "t_from_beta_se", "beta": 0.5, "se": 0.2, "reported": 2.5},
            {"id": "f", "type": "f_from_t", "t": 2.5, "reported": 6.25},
            {"id": "share", "type": "share_from_count", "count": 1, "total": 4, "reported": 25},
            {"id": "n", "type": "n_drift", "expected": 100, "observed": 98, "reported": -2},
        ]})
        self.assertEqual(output["counts"], {"match": 4, "mismatch": 0, "recomputed": 0})

    def test_mismatch_and_invalid_denominator(self) -> None:
        output = MODULE.run({"checks": [
            {"id": "t", "type": "t_from_beta_se", "beta": 0.5, "se": 0.2, "reported": 2.4},
        ]})
        self.assertEqual(output["results"][0]["status"], "mismatch")
        with self.assertRaisesRegex(ValueError, "total must be positive"):
            MODULE.run({"checks": [{"type": "share_from_count", "count": 1, "total": 0}]})

    def test_domain_inputs_fail_closed_instead_of_being_coerced(self) -> None:
        cases = (
            (
                {"type": "t_from_beta_se", "beta": 0.5, "se": -0.2},
                "se must be positive",
            ),
            (
                {"type": "share_from_count", "count": 1, "total": 4, "percent": "false"},
                "percent must be a boolean",
            ),
            (
                {"type": "grim_mean", "mean": "2.00", "n": 10, "decimals": 1.5},
                "decimals must be an integer",
            ),
            (
                {"type": "grim_mean", "mean": "2.00", "n": 10, "decimals": True},
                "decimals must be an integer",
            ),
        )
        for check, message in cases:
            with self.subTest(check=check), self.assertRaisesRegex(ValueError, message):
                MODULE.run({"checks": [check]})

    def check(self, **fields: object) -> dict:
        return MODULE.run({"checks": [fields]})["results"][0]

    def test_printed_numbers_allow_for_rounding(self) -> None:
        # Each of these is a correctly rounded table entry.
        correct = (
            {"type": "t_from_beta_se", "beta": "0.034", "se": "0.012", "reported": "2.91"},
            {"type": "t_from_beta_se", "beta": "0.012", "se": "0.005", "reported": "2.65"},
            {"type": "share_from_count", "count": 137, "total": 412, "reported": "33.3"},
            {"type": "sum", "values": ["33.3", "33.3", "33.3"], "reported": "100.0"},
        )
        wrong = (
            {"type": "t_from_beta_se", "beta": "0.034", "se": "0.012", "reported": "3.91"},
            {"type": "sum", "values": ["33.3", "33.3", "33.3"], "reported": "101.0"},
        )
        for expected, checks in (("match", correct), ("mismatch", wrong)):
            for check in checks:
                with self.subTest(check=check):
                    self.assertEqual(self.check(**check)["status"], expected)
        self.assertEqual(self.check(**correct[0])["interval"], ["2.68", "3"])

    def test_full_width_digits_are_numbers(self) -> None:
        check = {"type": "difference", "first": "－０．１５", "second": "１，２００．０", "reported": "－１２００．１５"}
        self.assertEqual(self.check(**check)["status"], "match")
        self.assertEqual(self.check(type="p_from_t", t="4.03", df="normal", reported="p＜0.01")["status"], "match")
        for wrong in ("0.05²", "一万", "12.5％"):
            with self.assertRaisesRegex(ValueError, "must be numeric"):
                self.check(**{**check, "reported": wrong})

    def test_explicit_tolerance_still_decides(self) -> None:
        check = {"type": "t_from_beta_se", "beta": "0.034", "se": "0.012", "reported": "2.91"}
        self.assertEqual(self.check(**check, tolerance="0.01")["status"], "mismatch")
        self.assertEqual(self.check(**check, tolerance="0.1")["status"], "match")

    def test_the_output_says_what_decided_the_status(self) -> None:
        check = {"type": "t_from_beta_se", "beta": "0.034", "se": "0.012"}
        rounding = "rounding of the printed digits"
        self.assertEqual(self.check(**check, reported="2.91")["tolerance"], rounding)
        self.assertEqual(self.check(**check, reported="2.91", tolerance="0.1")["tolerance"], "0.1")
        self.assertIsNone(self.check(**check)["tolerance"])
        interval = {"type": "ci_from_beta_se", "beta": "0.034", "se": "0.012", "critical_value": 1.96}
        self.assertEqual(self.check(**interval, reported=["0.010", "0.058"])["tolerance"], rounding)

    def test_mismatch_says_when_the_input_may_be_the_reason(self) -> None:
        exact = self.check(type="t_from_beta_se", beta=0.034, se=0.012, reported=2.91)
        self.assertEqual(exact["status"], "mismatch")
        self.assertIn("as strings", exact["note"])
        sign = self.check(type="t_from_beta_se", beta="\u22120.034", se="0.012", reported="2.91")
        self.assertEqual(sign["status"], "mismatch")
        self.assertIn("only the sign differs", sign["note"])
        self.assertNotIn(
            "note", self.check(type="t_from_beta_se", beta="0.034", se="0.012", reported="3.91")
        )

    def test_counts_given_as_strings_do_not_pass_as_rounded_numbers(self) -> None:
        self.assertEqual(self.check(type="sum", values=[12, 13], reported=26)["status"], "mismatch")
        for reported in ("26", 26):
            result = self.check(type="sum", values=["12", "13"], reported=reported)
            self.assertEqual(result["status"], "unresolved")
            self.assertIn("counts", result["note"])
        self.assertEqual(
            self.check(type="sum", values=["1,200", "13"], reported="1,213")["status"], "match"
        )

    def test_standard_error_printed_as_zero_is_unresolved(self) -> None:
        output = MODULE.run({"checks": [
            {"type": "t_from_beta_se", "beta": "0.01", "se": "0.00", "reported": "3.10"},
        ]})
        self.assertEqual(output["results"][0]["status"], "unresolved")
        self.assertEqual(output["results"][0]["interval"], ["1", "unbounded"])
        self.assertEqual(output["counts"]["unresolved"], 1)
        # Even so, the smallest possible ratio here is 999.
        far = self.check(type="t_from_beta_se", beta="5.00", se="0.00", reported="3.10")
        self.assertEqual(far["status"], "mismatch")

    def test_p_values_follow_the_declared_distribution(self) -> None:
        for t in (0.3, 1.0, 2.5, 12.706, 60.0):
            size = MODULE.Decimal(str(t))
            # The t distribution has closed forms for one and two degrees of freedom.
            self.assertAlmostEqual(
                float(MODULE.two_sided_p(size, MODULE.Decimal(1))),
                1 - 2 / math.pi * math.atan(t), places=12,
            )
            self.assertAlmostEqual(
                float(MODULE.two_sided_p(size, MODULE.Decimal(2))),
                1 - t / math.sqrt(2 + t * t), places=12,
            )
            self.assertAlmostEqual(
                float(MODULE.two_sided_p(size, MODULE.Decimal(1_000_000))),
                float(MODULE.two_sided_p(size, None)), places=6,
            )
        cases = (
            ({"t": "2.10", "df": 30, "reported": "0.044"}, "match"),
            ({"t": "2.10", "df": 30, "reported": "0.036"}, "mismatch"),
            ({"t": "2.10", "df": "normal", "reported": "0.036"}, "match"),
            ({"t": "2.10", "reported": "0.036"}, "unresolved"),
            ({"t": "2.10", "df": 30, "sides": 1, "reported": "0.022"}, "match"),
            ({"beta": "0.034", "se": "0.012", "df": "normal", "reported": "<0.01"}, "match"),
            ({"beta": "0.034", "se": "0.012", "df": "normal", "reported": "p < 0.005"}, "unresolved"),
            ({"beta": "0.031", "se": "0.019", "df": "normal", "reported": "<0.01"}, "mismatch"),
        )
        for check, expected in cases:
            with self.subTest(check=check):
                self.assertEqual(self.check(type="p_from_t", **check)["status"], expected)

    def test_stars_follow_the_table_legend(self) -> None:
        legend = {"*": 0.1, "**": 0.05, "***": 0.01}
        cases = (
            ({"beta": "0.031", "se": "0.019", "reported": "***"}, "mismatch"),
            # One printed digit allows anything from no star to three.
            ({"beta": "0.02", "se": "0.01", "reported": "**"}, "unresolved"),
            ({"beta": "0.251", "se": "0.102", "reported": "**"}, "match"),
            ({"beta": "0.251", "se": "0.102", "reported": ""}, "mismatch"),
        )
        for check, expected in cases:
            with self.subTest(check=check):
                result = self.check(type="stars", df="normal", thresholds=legend, **check)
                self.assertEqual(result["status"], expected)
        self.assertEqual(
            self.check(type="stars", p="0.03", reported="*", thresholds={"*": 0.05, "**": 0.01})["status"],
            "match",
        )
        with self.assertRaisesRegex(ValueError, "own legend"):
            self.check(type="stars", p="0.03", reported="*")

    def test_interval_difference_and_percent_change(self) -> None:
        interval = {"type": "ci_from_beta_se", "beta": "0.034", "se": "0.012", "critical_value": "1.96"}
        cases = (
            ({**interval, "reported": ["0.010", "0.058"]}, "match"),
            ({**interval, "reported": ["0.020", "0.058"]}, "mismatch"),
            ({"type": "difference", "first": "0.42", "second": "0.31", "reported": "0.12"}, "match"),
            ({"type": "difference", "first": "0.42", "second": "0.31", "reported": "0.14"}, "mismatch"),
            ({"type": "percent_change", "old": "1.20", "new": "1.35", "reported": "12.5"}, "match"),
            ({"type": "percent_change", "old": "1.20", "new": "1.35", "reported": "15.2"}, "mismatch"),
        )
        for check, expected in cases:
            with self.subTest(check=check):
                self.assertEqual(self.check(**check)["status"], expected)
        with self.assertRaisesRegex(ValueError, "critical_value is required"):
            self.check(type="ci_from_beta_se", beta="0.034", se="0.012")

    def test_two_proportions_from_counts_rates_or_the_pooled_rate(self) -> None:
        groups = {"type": "two_proportions", "treated_n": 120, "control_n": 120}
        counts = {**groups, "treated_count": 54, "control_count": 42}
        rates = {**groups, "treated_rate": "45.0", "control_rate": "35.0", "percent": True}
        pooled = {**groups, "pooled_rate": "0.400", "difference": "0.100", "percent": False}
        for check in (counts, rates, pooled):
            with self.subTest(check=check):
                self.assertEqual(self.check(**check, reported="0.11")["status"], "match")
                wrong = self.check(**check, reported="0.01")
                self.assertEqual(wrong["status"], "mismatch")
                details = wrong["details"]
                self.assertAlmostEqual(float(details["se"]["value"]), 0.0629153, places=6)
                self.assertAlmostEqual(
                    float(details["detectable_effect"]["value"]), 2.8 * 0.0629153, places=5
                )
                # In a group-assigned trial this number is too small, so it says what it assumes.
                self.assertIn("independent observations", details["detectable_effect"]["assumption"])
        self.assertEqual(self.check(**rates, statistic="se", reported="6.3")["status"], "match")
        # The reported standard error may use another usual formula.
        self.assertEqual(
            self.check(**counts, statistic="se", reported="0.0635")["status"], "match"
        )

    def test_two_proportions_accepts_every_standard_test(self) -> None:
        counts = {
            "type": "two_proportions", "treated_count": 22, "treated_n": 30,
            "control_count": 339, "control_n": 400,
        }
        # In order: a t-test with unequal variances, a continuity-corrected test, an exact
        # test, and standard errors with the HC2 and HC3 corrections.
        for statistic, reported in (
            ("p", "0.185"), ("p", "0.166"), ("p", "0.119"), ("se", "0.0841"), ("se", "0.0854"),
        ):
            with self.subTest(statistic=statistic, reported=reported):
                self.assertEqual(
                    self.check(**counts, statistic=statistic, reported=reported)["status"], "match"
                )
        # An exact test does not rescue a p-value that no test gives.
        table = {**counts, "treated_count": 54, "treated_n": 120, "control_count": 42, "control_n": 120}
        self.assertEqual(self.check(**table, reported="0.147")["status"], "match")
        self.assertEqual(self.check(**table, reported="0.04")["status"], "mismatch")
        self.assertEqual(self.check(**table, reported="0.30")["status"], "mismatch")
        self.assertAlmostEqual(float(MODULE.exact_p(3, 4, 1, 4)), 34 / 70, places=12)

    def test_two_proportions_without_variation_is_not_reported_as_no_difference(self) -> None:
        result = self.check(
            type="two_proportions", treated_count=120, treated_n=120, control_count=0, control_n=120,
        )
        self.assertEqual((result["recomputed"], result["details"]["z"]["value"]), ("0", "unbounded"))

    def test_two_proportions_stays_open_when_the_inputs_cannot_settle_it(self) -> None:
        groups = {"type": "two_proportions", "treated_n": 50, "control_n": 50, "percent": True}
        impossible = self.check(**groups, treated_rate="45.0", control_rate="30.0", reported="0.01")
        self.assertEqual(impossible["status"], "unresolved")
        self.assertIn("whole number of people", impossible["note"])
        small = self.check(**groups, treated_rate="16.0", control_rate="2.0", reported="0.30")
        self.assertEqual(small["status"], "unresolved")
        self.assertIn("exact test", small["note"])
        with self.assertRaisesRegex(ValueError, "percentages"):
            self.check(
                type="two_proportions", treated_n=50, control_n=50,
                treated_rate="46.0", control_rate="30.0",
            )

    def test_every_documented_example_runs(self) -> None:
        text = (ROOT / "econ-review" / "references" / "verification-protocol.md").read_text(
            encoding="utf-8"
        )
        examples = {
            name: json.loads(example)
            for name, example in re.findall(r"^\| `(\w+)` \| `(\{.*?\})`(?:;| \|)", text, re.MULTILINE)
        }
        source = SCRIPT.read_text(encoding="utf-8")
        supported = set(re.findall(r'kind == "(\w+)"', source)) | set(MODULE.SPECIAL_CHECKS)
        self.assertEqual(set(examples), supported)
        statuses = {name: self.check(**example)["status"] for name, example in examples.items()}
        self.assertEqual(
            {name for name, status in statuses.items() if status != "match"}, {"stars", "grim_mean"}
        )

    def test_grim_check(self) -> None:
        consistent = MODULE.run({"checks": [
            {"id": "grim", "type": "grim_mean", "mean": "2.00", "n": 10, "decimals": 2},
        ]})
        self.assertEqual(consistent["results"][0]["status"], "match")
        self.assertIn("compatible with an integer-valued sample mean", consistent["results"][0]["interpretation"])
        inconsistent = MODULE.run({"checks": [
            {"id": "grim", "type": "grim_mean", "mean": "2.05", "n": 10, "decimals": 2},
        ]})
        self.assertEqual(inconsistent["results"][0]["status"], "mismatch")
        self.assertIn("not compatible", inconsistent["results"][0]["interpretation"])
        with self.assertRaisesRegex(ValueError, "omit reported"):
            MODULE.run({"checks": [
                {"id": "grim", "type": "grim_mean", "mean": "2.00", "n": 10, "reported": 0},
            ]})

    def test_cli_output_uses_atomic_lf_only_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "input.json"
            output = root / "result.json"
            source.write_text(
                json.dumps({"checks": [{"id": "n", "type": "sum", "values": [1, 2]}]}),
                encoding="utf-8",
            )
            with (
                mock.patch.object(
                    sys,
                    "argv",
                    [str(SCRIPT), str(source), "--output", str(output)],
                ),
                mock.patch.object(
                    Path,
                    "write_text",
                    side_effect=AssertionError("canonical output must not use text mode"),
                ),
            ):
                self.assertEqual(MODULE.main(), 0)
            raw = output.read_bytes()
            self.assertNotIn(b"\r", raw)
            self.assertEqual(json.loads(raw), MODULE.run({
                "checks": [{"id": "n", "type": "sum", "values": [1, 2]}]
            }))


if __name__ == "__main__":
    unittest.main()
