"""Checks on the design lenses under references/gates/."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REFERENCES = Path(__file__).resolve().parents[1] / "econ-review" / "references"
CHECK = re.compile(r"^### ((?:DID|IV|RD|RCT|SS|EX|SC|LP)-\d\d) — .+$", re.MULTILINE)


def lenses() -> dict[str, str]:
    return {
        path.stem: path.read_text(encoding="utf-8")
        for path in sorted((REFERENCES / "gates").glob("*.md"))
    }


def checks(text: str) -> dict[str, str]:
    """Return the body of each conditional check, by its ID."""
    section = text.split("\n## Conditional checks\n", 1)[1].split("\n## ", 1)[0]
    parts = CHECK.split(section)
    return {name: body.strip() for name, body in zip(parts[1::2], parts[2::2])}


def word_runs(text: str, length: int) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(words[i:i + length]) for i in range(len(words) - length + 1)}


class DesignLensTests(unittest.TestCase):
    def test_every_check_opens_by_saying_when_it_applies(self) -> None:
        for lens, text in lenses().items():
            for name, body in checks(text).items():
                with self.subTest(lens, check=name):
                    self.assertTrue(body.startswith("**Trigger:** "), body[:80])

    def test_checks_named_anywhere_exist(self) -> None:
        texts = lenses()
        known = {name for text in texts.values() for name in checks(text)}
        for lens, text in texts.items():
            named = set(re.findall(r"\b(?:DID|IV|RD|RCT|SS|EX|SC|LP)-\d\d\b", text))
            with self.subTest(lens):
                self.assertEqual(named - known, set())

    def test_lenses_point_to_the_general_advice_and_do_not_repeat_it(self) -> None:
        general = (REFERENCES / "inference-audit.md").read_text(encoding="utf-8")
        general_runs = word_runs(general.split("\n## Verified", 1)[0], 8)
        for lens, text in lenses().items():
            with self.subTest(lens):
                own = word_runs(text.split("\n## Verified", 1)[0], 8)
                self.assertEqual(sorted(own & general_runs), [])

    def test_lessons_from_the_trials_stay_in_the_checks(self) -> None:
        """Each entry is a defect that a trial paper or a simulation exposed.

        The first group helps a reviewer find an error. The second keeps a
        reviewer from criticizing a choice that is sound.
        """
        bodies = {name: body for text in lenses().values() for name, body in checks(text).items()}
        finds = {
            # A lagged state built with later data passes if only its date is checked.
            "LP-06": ("Hodrick-Prescott", "centered moving average", "do not assert which way"),
            # A competing shock with the same signs is a larger problem than the prior.
            "LP-07": ("which other shocks, or mixtures of shocks",),
            # Independent horizons make the error of a summed response far too small.
            "LP-08": ("covariances across horizons",),
            # A leave-two-out value below 1/N has no guarantee below 1/N.
            "SC-05": ("still 1/N",),
            # The bounds are for people observed under either assignment.
            "RCT-03": ("people who would respond in either arm",),
        }
        spares = {
            "LP-01": ("ask for them in a minor comment at most",),
            "LP-05": ("Persistence alone is not enough",),
            "LP-06": ("A constant threshold does not raise this point",),
            "LP-07": ("Leaving the main outcome unrestricted is not a defect",),
            "LP-08": ("clearly labelled 68 percent band is not a finding",),
            "SS-02": ("unless the shocks average zero",),
        }
        for group in (finds, spares):
            for name, phrases in group.items():
                for phrase in phrases:
                    with self.subTest(name, phrase=phrase):
                        self.assertIn(phrase, bodies[name])
        general = (REFERENCES / "inference-audit.md").read_text(encoding="utf-8")
        self.assertIn("Do not carry the size of that correction over to two-stage least squares", general)


if __name__ == "__main__":
    unittest.main()
