#!/usr/bin/env python3
"""Recompute bounded statistical and accounting checks from declared numeric inputs.

Give a printed number as a string, exactly as the paper prints it ("0.10"). The
check then allows for the rounding of every input and of the reported result.
A JSON number is taken as exact, which suits counts.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from east_asian import one_width  # noqa: E402
from safe_io import atomic_write_bytes, strict_json_load  # noqa: E402


DEFAULT_TOLERANCE = Decimal("0.000001")
# What the output gives as the tolerance when the printed digits decide the status.
ROUNDING_RULE = "rounding of the printed digits"
INFINITY = Decimal("Infinity")
# 1.96 + 0.84: the smallest effect found 80 percent of the time at the 5 percent level.
DETECTABLE_EFFECT_FACTOR = Decimal("2.8")
# Goes with the detectable effect, which is too small when people were assigned in groups.
DETECTABLE_EFFECT_LIMIT = (
    "Assumes independent observations and no covariates. Otherwise use 2.8 times the paper's own "
    "standard error, if that error reflects the design. When the control rate is low and there "
    "are few events (say, under 50), the power to find an increase of this size is clearly below 80 percent."
)


class Range(NamedTuple):
    """A value and the smallest and largest numbers that print as it."""

    value: Decimal
    low: Decimal
    high: Decimal


def decimal(value: Any, label: str) -> Decimal:
    text = one_width(str(value)).strip().replace("\u2212", "-").replace("\u2013", "-")
    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        text = text.replace(",", "")
    try:
        result = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not result.is_finite():
        raise ValueError(f"{label} must be finite")
    return result


def exact(value: Decimal) -> Range:
    return Range(value, value, value)


def printed(value: Any, label: str) -> Range:
    """Read a number; a string also stands for everything that rounds to it."""
    number = decimal(value, label)
    if not isinstance(value, str):
        return exact(number)
    half = Decimal(5).scaleb(number.as_tuple().exponent - 1)
    return Range(number, number - half, number + half)


def positive_integer(value: Any, label: str) -> Decimal:
    number = decimal(value, label)
    if number <= 0 or number != number.to_integral_value():
        raise ValueError(f"{label} must be a positive integer")
    return number


def standard_error(value: Any) -> Range:
    """Read a standard error. One printed as 0.00 is small and positive, not zero."""
    se = printed(value, "se")
    if se.value < 0 or se.high <= 0:
        raise ValueError("se must be positive")
    return Range(se.value, max(se.low, Decimal(0)), se.high)


def divide(top: Range, bottom: Range) -> Range:
    """Divide by a non-negative range; the result is unbounded if that range reaches zero."""
    ends = []
    for numerator in (top.low, top.high):
        for denominator in (bottom.low, bottom.high):
            if denominator:
                ends.append(numerator / denominator)
            elif numerator:
                ends.append(INFINITY.copy_sign(numerator))
            else:
                ends.append(Decimal(0))
    value = top.value / bottom.value if bottom.value else top.value / bottom.high
    return Range(value, min(ends), max(ends))


def t_statistic(check: dict[str, Any]) -> Range:
    if check.get("t") is not None:
        return printed(check["t"], "t")
    return divide(printed(check.get("beta"), "beta"), standard_error(check.get("se")))


def _beta_fraction(a: float, b: float, x: float) -> float:
    """Continued fraction of the incomplete beta function (modified Lentz method)."""
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    result = d
    for m in range(1, 1000):
        for term in (
            m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
            -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)),
        ):
            d = 1.0 + term * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + term / c
            c = c if abs(c) > tiny else tiny
            result *= c * d
        if abs(c * d - 1.0) < 1e-15:
            break
    return result


def two_sided_p(statistic: Decimal, df: Decimal | None) -> Decimal:
    """Two-sided p-value from the t distribution, or from the normal when df is None."""
    size = abs(statistic)
    if size.is_infinite():
        return Decimal(0)
    t = float(size)
    if df is None or df > 1_000_000:
        return Decimal(math.erfc(t / math.sqrt(2.0)))
    if t == 0:
        return Decimal(1)
    a, b = float(df) / 2.0, 0.5
    x, y = float(df) / (float(df) + t * t), t * t / (float(df) + t * t)
    if x == 0:
        return Decimal(0)
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(y)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return Decimal(front * _beta_fraction(a, b, x) / a)
    return Decimal(1.0 - front * _beta_fraction(b, a, y) / b)


def exact_p(x1: int, n1: int, x0: int, n0: int) -> Decimal:
    """Two-sided Fisher exact p-value: all tables no more likely than the observed one."""
    def ways(n: int, k: int) -> float:
        return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)

    successes = x1 + x0
    logs = [
        ways(n1, k) + ways(n0, successes - k) - ways(n1 + n0, successes)
        for k in range(max(0, successes - n0), min(n1, successes) + 1)
    ]
    observed = logs[x1 - max(0, successes - n0)]
    return Decimal(min(1.0, sum(math.exp(value) for value in logs if value <= observed + 1e-7)))


def p_range(statistic: Range, *, value_df: Decimal | None, low_df: Decimal | None,
            high_df: Decimal | None) -> Range:
    sizes = [abs(statistic.low), abs(statistic.high)]
    smallest = Decimal(0) if statistic.low <= 0 <= statistic.high else min(sizes)
    return Range(
        two_sided_p(statistic.value, value_df),
        two_sided_p(max(sizes), low_df),
        two_sided_p(smallest, high_df),
    )


def declared_p(check: dict[str, Any]) -> tuple[Range, str | None]:
    """Return the p-value, and a note when the paper's distribution was not declared."""
    df = check.get("df")
    if df is None:
        note = 'State df as a whole number, or "normal" if the paper uses the normal distribution.'
        degrees = None
    else:
        note = None
        degrees = None if df == "normal" else positive_integer(df, "df")
    p = p_range(t_statistic(check), value_df=degrees, low_df=degrees, high_df=degrees)
    sides = check.get("sides", 2)
    if sides not in (1, 2) or isinstance(sides, bool):
        raise ValueError("sides must be 1 or 2")
    return (p if sides == 2 else Range(*(part / 2 for part in p))), note


def star_rule(check: dict[str, Any]) -> list[tuple[str, Decimal]]:
    """Return the table's own star legend, weakest mark first."""
    thresholds = check.get("thresholds")
    if not isinstance(thresholds, dict) or not thresholds:
        raise ValueError('thresholds must give the table\'s own legend, such as {"*": 0.1, "**": 0.05}')
    rule = [(str(mark), decimal(level, "thresholds")) for mark, level in thresholds.items()]
    if any(not 0 < level < 1 for _mark, level in rule):
        raise ValueError("thresholds must lie between 0 and 1")
    return sorted(rule, key=lambda item: item[1], reverse=True)


def arm_rate(check: dict[str, Any], arm: str, scale: Decimal) -> tuple[Range, Decimal]:
    """Return one group's rate, limited to rates that a whole number of people can produce."""
    n = positive_integer(check.get(f"{arm}_n"), f"{arm}_n")
    if check.get(f"{arm}_count") is not None:
        count = decimal(check[f"{arm}_count"], f"{arm}_count")
        if not 0 <= count <= n or count != count.to_integral_value():
            raise ValueError(f"{arm}_count must be a whole number between 0 and {arm}_n")
        return exact(count / n), n
    rate = printed(check.get(f"{arm}_rate"), f"{arm}_rate")
    return Range(*(part / scale for part in rate)), n


def two_proportions(check: dict[str, Any]) -> tuple[dict[str, Range], str | None, bool]:
    """Compare a yes-or-no outcome between two groups.

    The ranges cover the rounding of the inputs and the usual formulas for the
    standard error: robust with any small-sample correction, pooled under the
    null, and ordinary least squares. The p-value also covers unequal variances,
    a continuity correction, and an exact test, so that a paper is not called
    wrong for its choice of a standard test. Every standard error, and so the
    detectable effect, assumes independent observations. The last result says
    whether the inputs leave the comparison open.
    """
    statistic = check.get("statistic", "p")
    if statistic not in ("se", "z", "p", "difference"):
        raise ValueError("statistic must be se, z, p, or difference")
    percent = check.get("percent")
    if percent is not None and not isinstance(percent, bool):
        raise ValueError("percent must be a boolean")
    if percent is None and any(
        check.get(key) is not None for key in ("treated_rate", "control_rate", "pooled_rate")
    ):
        raise ValueError("percent must say whether the rates are percentages (true) or shares (false)")
    scale = Decimal(100 if percent else 1)
    if check.get("pooled_rate") is not None:
        n1 = positive_integer(check.get("treated_n"), "treated_n")
        n0 = positive_integer(check.get("control_n"), "control_n")
        pooled = Range(*(part / scale for part in printed(check["pooled_rate"], "pooled_rate")))
        gap = Range(*(part / scale for part in printed(check.get("difference"), "difference")))
        up, down = n0 / (n1 + n0), n1 / (n1 + n0)
        treated = Range(
            pooled.value + up * gap.value, pooled.low + up * gap.low, pooled.high + up * gap.high,
        )
        control = Range(
            pooled.value - down * gap.value, pooled.low - down * gap.high,
            pooled.high - down * gap.low,
        )
    else:
        treated, n1 = arm_rate(check, "treated", scale)
        control, n0 = arm_rate(check, "control", scale)
    total = n1 + n0
    if total <= 2:
        raise ValueError("two_proportions needs more than two people")

    note = None
    arms = []
    for label, rate, n in (("treated", treated, n1), ("control", control, n0)):
        if not 0 <= rate.value <= 1:
            raise ValueError(f"the {label} rate must lie between 0 and 1; check percent")
        slack = Decimal("1e-9")
        low = max((rate.low * n - slack).to_integral_value(rounding="ROUND_CEILING"), Decimal(0))
        high = min((rate.high * n + slack).to_integral_value(rounding="ROUND_FLOOR"), n)
        if low > high:
            note = (
                f"No whole number of people out of {n} gives the {label} rate. It may be weighted, "
                "adjusted, or based on another sample."
            )
            arms.append(Range(rate.value, max(rate.low, Decimal(0)), min(rate.high, Decimal(1))))
        else:
            arms.append(Range(rate.value, low / n, high / n))
    treated, control = arms

    def variances(p1: Decimal, p0: Decimal) -> tuple[Decimal, Decimal, Decimal]:
        share = (n1 * p1 + n0 * p0) / total
        inverse = 1 / n1 + 1 / n0
        within = n1 * p1 * (1 - p1) + n0 * p0 * (1 - p0)
        return (
            p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0,
            share * (1 - share) * inverse,
            within / total * inverse,
        )

    half = Decimal("0.5")
    grid1 = (treated.low, treated.high, min(max(half, treated.low), treated.high))
    grid0 = (control.low, control.high, min(max(half, control.low), control.high))
    spread = [
        variance for p1 in grid1 for p0 in grid0 for variance in variances(p1, p0)
    ]
    # Small-sample corrections raise the standard error by at most this factor:
    # division by the sample size less two, or HC2 and HC3 within each group.
    correction = max(
        (total / (total - 2)).sqrt(), *(n / (n - 1) for n in (n1, n0) if n > 1),
    )
    se = Range(
        variances(treated.value, control.value)[0].sqrt(), min(spread).sqrt(),
        max(spread).sqrt() * correction,
    )
    difference = Range(
        treated.value - control.value, treated.low - control.high, treated.high - control.low,
    )

    # The ratio rises with the treated rate and falls with the control rate.
    def ratios(p1: Decimal, p0: Decimal, shrink: Decimal = Decimal(0)) -> list[Decimal]:
        gap = p1 - p0
        gap = max(abs(gap) - shrink, Decimal(0)).copy_sign(gap)
        found = []
        for variance in variances(p1, p0):
            if variance:
                found += [gap / variance.sqrt(), gap / variance.sqrt() / correction]
            else:
                found.append(INFINITY.copy_sign(gap) if gap else Decimal(0))
        return found

    z = Range(
        ratios(treated.value, control.value)[0],
        min(ratios(treated.low, control.high)), max(ratios(treated.high, control.low)),
    )
    # A continuity correction moves the groups half a person closer.
    half_person = half * (1 / n1 + 1 / n0)
    closest = Range(
        z.value, min(ratios(treated.low, control.high, half_person)),
        max(ratios(treated.high, control.low, half_person)),
    )
    exact_values = [
        exact_p(int(round(p1 * n1)), int(n1), int(round(p0 * n0)), int(n0))
        for p1, p0 in {
            (treated.low, control.high), (treated.value, control.value), (treated.high, control.low),
        }
    ] if total <= 100_000 else []
    p = Range(
        two_sided_p(z.value, None),
        min(p_range(z, value_df=None, low_df=None, high_df=None).low, *exact_values, Decimal(1)),
        max(
            p_range(
                closest, value_df=None, low_df=None, high_df=max(min(n1, n0) - 1, Decimal(1)),
            ).high,
            *exact_values, Decimal(0),
        ),
    )
    cells = min(
        treated.value * n1, (1 - treated.value) * n1, control.value * n0, (1 - control.value) * n0,
    )
    if cells < 5 and statistic in ("z", "p") and note is None:
        note = "A cell has fewer than five people, so only an exact test can settle the p-value."
    factor = DETECTABLE_EFFECT_FACTOR
    return {
        "treated_rate": treated,
        "control_rate": control,
        "difference": difference,
        "se": se,
        "z": z,
        "p": p,
        "detectable_effect": Range(factor * se.value, factor * se.low, factor * se.high),
    }, note, note is not None


def compare(value: Range, reported: Range, slack: Decimal) -> str:
    if value.low - slack > reported.high or value.high + slack < reported.low:
        return "mismatch"
    return "match" if value.low.is_finite() and value.high.is_finite() else "unresolved"


def text_of(number: Decimal) -> str:
    """Write a number plainly, with at most 15 significant digits."""
    if not number.is_finite():
        return "unbounded"
    if 0 < abs(number) < Decimal("1e-9"):
        return f"{number:.3E}"
    if number != number.to_integral_value():
        with localcontext() as context:
            context.prec = 15
            number = +number
    return format(number.normalize(), "f")


def recompute(check: dict[str, Any]) -> dict[str, Any]:
    kind = check.get("type")
    tolerance = decimal(check.get("tolerance", DEFAULT_TOLERANCE), "tolerance")
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")
    fixed_tolerance = check.get("tolerance") is not None
    with localcontext() as context:
        context.prec = 40
        note: str | None = None
        undecided = False
        details: dict[str, Range] = {}
        if kind in SPECIAL_CHECKS:
            if fixed_tolerance:
                raise ValueError(f"tolerance does not apply to {kind}")
            return SPECIAL_CHECKS[kind](check)
        if kind == "t_from_beta_se":
            value = divide(printed(check.get("beta"), "beta"), standard_error(check.get("se")))
        elif kind == "f_from_t":
            t_value = printed(check.get("t"), "t")
            squares = [t_value.low * t_value.low, t_value.high * t_value.high]
            crosses_zero = t_value.low <= 0 <= t_value.high
            value = Range(
                t_value.value * t_value.value, Decimal(0) if crosses_zero else min(squares),
                max(squares),
            )
        elif kind == "share_from_count":
            count, total = decimal(check.get("count"), "count"), decimal(check.get("total"), "total")
            if total <= 0:
                raise ValueError("total must be positive")
            share = count / total
            percent = check.get("percent", True)
            if not isinstance(percent, bool):
                raise ValueError("percent must be a boolean")
            value = exact(share * 100 if percent else share)
        elif kind == "residual_df":
            n, parameters = decimal(check.get("n"), "n"), decimal(check.get("parameters"), "parameters")
            value = exact(n - parameters)
        elif kind == "sum":
            values = check.get("values")
            if not isinstance(values, list) or not values:
                raise ValueError("values must be a non-empty array")
            parts = [printed(item, "values item") for item in values]
            value = Range(*(sum(column, Decimal(0)) for column in zip(*parts)))
        elif kind == "difference":
            first, second = printed(check.get("first"), "first"), printed(check.get("second"), "second")
            value = Range(
                first.value - second.value, first.low - second.high, first.high - second.low,
            )
        elif kind == "percent_change":
            old, new = printed(check.get("old"), "old"), printed(check.get("new"), "new")
            if old.value < 0 or old.high <= 0:
                raise ValueError("old must be positive")
            ratio = divide(new, Range(old.value, max(old.low, Decimal(0)), old.high))
            value = Range(*(100 * (part - 1) for part in ratio))
        elif kind == "n_drift":
            expected = decimal(check.get("expected"), "expected")
            observed = decimal(check.get("observed"), "observed")
            value = exact(observed - expected)
        elif kind == "p_from_t":
            value, note = declared_p(check)
            undecided = note is not None
        elif kind == "two_proportions":
            details, note, undecided = two_proportions(check)
            statistic = check.get("statistic", "p")
            value = details[statistic]
            if statistic in ("se", "difference") and check.get("percent"):
                value = Range(*(100 * part for part in value))
        elif kind == "grim_mean":
            if check.get("reported") is not None:
                raise ValueError("grim_mean derives compatibility from mean and n; omit reported")
            mean, n = decimal(check.get("mean"), "mean"), decimal(check.get("n"), "n")
            if n <= 0 or n != n.to_integral_value():
                raise ValueError("n must be a positive integer")
            decimals = check.get("decimals", 2)
            if not isinstance(decimals, int) or isinstance(decimals, bool):
                raise ValueError("decimals must be an integer")
            if decimals < 0 or decimals > 12:
                raise ValueError("decimals must be between 0 and 12")
            scaled = mean * n
            rounding_slack = Decimal("0.5") * (Decimal(10) ** (-decimals)) * n
            distance = abs(scaled - scaled.to_integral_value())
            value = exact(distance)
            check = {**check, "reported": 0, "tolerance": str(rounding_slack)}
            tolerance, fixed_tolerance = rounding_slack, True
        else:
            raise ValueError(f"unsupported check type: {kind!r}")

        reported_raw = check.get("reported")
        below = (
            re.fullmatch(r"\s*(?:p\s*)?<\s*(\S+)\s*", one_width(reported_raw), re.IGNORECASE)
            if isinstance(reported_raw, str) else None
        )
        if below:
            # A statement such as "p < 0.01" is a bound, not a value.
            limit = decimal(below.group(1), "reported")
            reported, shown = Range(limit, -INFINITY, limit), f"<{limit}"
            difference = None
            if value.low >= limit:
                status = "mismatch"
            else:
                status = "match" if value.high < limit else "unresolved"
        else:
            reported = printed(reported_raw, "reported") if reported_raw is not None else None
            shown = None if reported is None else text_of(reported.value)
            difference = abs(value.value - reported.value) if reported is not None else None
            if reported is None:
                status = "recomputed"
            elif fixed_tolerance:
                status = "match" if difference <= tolerance else "mismatch"
            else:
                status = compare(value, reported, tolerance)
        if status != "recomputed" and undecided:
            status = "unresolved"
        elif status == "unresolved":
            note = "The printed digits are too few to settle this. Look for more decimals."
        elif status == "match" and kind in {"sum", "difference"} and not fixed_tolerance and (
            difference > tolerance and whole_number_strings(check)
        ):
            status = "unresolved"
            note = "If these are counts, give them as JSON numbers: counted exactly, they do not agree."
        elif status == "mismatch" and not fixed_tolerance:
            note = mismatch_note(check, value, reported, tolerance)

        result = {
            "id": check.get("id"),
            "type": kind,
            "recomputed": text_of(value.value),
            "reported": shown,
            "absolute_difference": None if difference is None else text_of(difference),
            "tolerance": (
                text_of(tolerance) if fixed_tolerance
                else None if status == "recomputed" else ROUNDING_RULE
            ),
            "status": status,
            "source_locator": check.get("source_locator"),
        }
        if value.low != value.high:
            result["interval"] = [text_of(value.low), text_of(value.high)]
        if details:
            result["details"] = {
                name: {"value": text_of(part.value), "interval": [text_of(part.low), text_of(part.high)]}
                for name, part in details.items()
            }
            result["details"]["detectable_effect"]["assumption"] = DETECTABLE_EFFECT_LIMIT
        if note:
            result["note"] = note
        if kind == "grim_mean":
            result["interpretation"] = (
                "compatible with an integer-valued sample mean at the declared precision"
                if status == "match"
                else "not compatible with an integer-valued sample mean at the declared precision"
            )
        return result


def whole_number_strings(check: dict[str, Any]) -> bool:
    inputs = check["values"] if check["type"] == "sum" else [check["first"], check["second"]]
    return all(
        decimal(item, "item").as_tuple().exponent >= 0 for item in [*inputs, check["reported"]]
    )


def mismatch_note(
    check: dict[str, Any], value: Range, reported: Range, tolerance: Decimal,
) -> str | None:
    """Point out a mismatch that comes from the input rather than from the paper."""
    mirrored = Range(-reported.value, -reported.high, -reported.low)
    if reported.low.is_finite() and compare(value, mirrored, tolerance) == "match":
        return "The sizes agree and only the sign differs. The paper may report an absolute value."

    def as_printed(item: Any) -> Any:
        if isinstance(item, float):
            return str(item)
        return [as_printed(part) for part in item] if isinstance(item, list) else item

    retyped = {key: as_printed(item) for key, item in check.items()}
    if retyped != check and recompute(retyped)["status"] != "mismatch":
        return (
            "JSON numbers are taken as exact, and rounding alone could explain this. Give printed "
            'numbers as strings, such as "0.10", and run the check again.'
        )
    return None


def recompute_stars(check: dict[str, Any]) -> dict[str, Any]:
    """Compare significance stars with the table's own legend."""
    rule = star_rule(check)
    if check.get("p") is not None:
        p, note = printed(check["p"], "p"), None
    else:
        p, note = declared_p(check)

    def marks(level: Decimal) -> int:
        return sum(level < threshold for _mark, threshold in rule)

    names = ["", *(mark for mark, _level in rule)]
    fewest, most = marks(p.high), marks(p.low)
    reported = check.get("reported")
    if reported is None:
        status = "recomputed"
    else:
        reported = str(reported).strip()
        if reported not in names:
            raise ValueError("reported stars must be empty or appear in thresholds")
        place = names.index(reported)
        if note:
            status = "unresolved"
        elif not fewest <= place <= most:
            status = "mismatch"
        elif fewest != most:
            status = "unresolved"
            note = "The printed digits allow more than one star level, including the one reported."
        else:
            status = "match"
    result = {
        "id": check.get("id"),
        "type": "stars",
        "recomputed": names[marks(p.value)],
        "reported": reported,
        "absolute_difference": None,
        "tolerance": None if status == "recomputed" else ROUNDING_RULE,
        "status": status,
        "source_locator": check.get("source_locator"),
        "interval": [names[fewest], names[most]],
        "details": {"p": {"value": text_of(p.value), "interval": [text_of(p.low), text_of(p.high)]}},
    }
    if note:
        result["note"] = note
    return result


def recompute_interval(check: dict[str, Any]) -> dict[str, Any]:
    """Rebuild a confidence interval from an estimate, a standard error and a critical value."""
    if check.get("critical_value") is None:
        raise ValueError("critical_value is required, such as 1.96 or the value the paper uses")
    critical = decimal(check["critical_value"], "critical_value")
    if critical <= 0:
        raise ValueError("critical_value must be positive")
    beta, se = printed(check.get("beta"), "beta"), standard_error(check.get("se"))
    bounds = [
        Range(
            beta.value - critical * se.value, beta.low - critical * se.high,
            beta.high - critical * se.low,
        ),
        Range(
            beta.value + critical * se.value, beta.low + critical * se.low,
            beta.high + critical * se.high,
        ),
    ]
    reported = check.get("reported")
    differences = None
    if reported is None:
        status, shown = "recomputed", None
    else:
        if not isinstance(reported, list) or len(reported) != 2:
            raise ValueError("reported must be the lower and upper bound of the interval")
        ends = [printed(item, "reported") for item in reported]
        outcomes = [compare(bound, end, DEFAULT_TOLERANCE) for bound, end in zip(bounds, ends)]
        status = "mismatch" if "mismatch" in outcomes else "match"
        shown = [text_of(end.value) for end in ends]
        differences = [text_of(abs(bound.value - end.value)) for bound, end in zip(bounds, ends)]
    return {
        "id": check.get("id"),
        "type": "ci_from_beta_se",
        "recomputed": [text_of(bound.value) for bound in bounds],
        "reported": shown,
        "absolute_difference": differences,
        "tolerance": None if status == "recomputed" else ROUNDING_RULE,
        "status": status,
        "source_locator": check.get("source_locator"),
        "interval": [[text_of(bound.low), text_of(bound.high)] for bound in bounds],
    }


SPECIAL_CHECKS = {"stars": recompute_stars, "ci_from_beta_se": recompute_interval}


def run(payload: dict[str, Any]) -> dict[str, Any]:
    checks = payload.get("checks")
    if not isinstance(checks, list) or not checks:
        raise ValueError("input must contain a non-empty checks array")
    results = []
    for index, check in enumerate(checks):
        if not isinstance(check, dict):
            raise ValueError(f"checks[{index}] must be an object")
        try:
            results.append(recompute(check))
        except ValueError as exc:
            raise ValueError(f"checks[{index}]: {exc}") from exc
    statuses = ["match", "mismatch", "recomputed"]
    if any(result["status"] == "unresolved" for result in results):
        statuses.append("unresolved")
    return {
        "schema_version": "0.1",
        "results": results,
        "counts": {
            status: sum(result["status"] == status for result in results) for status in statuses
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON file containing a checks array")
    parser.add_argument("--output", type=Path, help="Write JSON output here; stdout otherwise")
    args = parser.parse_args()
    try:
        payload = strict_json_load(args.input)
        if not isinstance(payload, dict):
            raise ValueError("input root must be an object")
        rendered = json.dumps(run(payload), indent=2) + "\n"
        if args.output:
            atomic_write_bytes(
                args.output.parent,
                args.output.name,
                rendered.encode("utf-8"),
            )
        else:
            print(rendered, end="")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(1, f"stat recomputation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    from cli_io import configure_utf8_stdio

    configure_utf8_stdio()
    raise SystemExit(main())
