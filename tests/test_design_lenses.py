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
        """Each entry is a defect that a trial paper, a simulation, or a close reading exposed.

        The first group helps a reviewer find an error. The second keeps a
        reviewer from criticizing a choice that is sound.
        """
        bodies = {name: body for text in lenses().values() for name, body in checks(text).items()}
        finds = {
            # An instrument tied to earlier shocks fails in local projections too.
            "LP-03": ("related only to the current shock of interest, not to earlier shocks",),
            # With a persistent outcome and shock and no lags, robust errors fail in long samples too.
            "LP-05": ("in a sample of any length", "Without them, robust errors can be much too small"),
            # A lagged state built with later data passes if only its date is checked.
            "LP-06": ("Hodrick-Prescott", "centered moving average", "do not assert which way"),
            # A competing shock with the same signs is a larger problem than the prior.
            # Percentiles of draws depend on the prior even when a paper calls them a confidence band.
            "LP-07": ("which other shocks, or mixtures of shocks", "even if called a confidence band"),
            # Independent horizons make the error of a summed response far too small.
            "LP-08": ("covariances across horizons",),
            # A leave-two-out value below 1/N has no guarantee below 1/N.
            "SC-05": ("still 1/N", "With several treated at once, count the possible sets",
                      "the same estimates would be ranked", "breaks the second condition"),
            # No fit or donor check sees a shock that misses the donors.
            "SC-01": ("another event that hit the treated unit, but not its donors",),
            # A negative donor weight turns the sign of the contamination around.
            "SC-02": ("a negative weight reverses this",),
            # Local conditions move national averages too when shares are related to them.
            "SS-02": ("leaving out the unit removes only the mechanical link",),
            # Parallel changes do not justify a cross-section in levels.
            "SS-03": ("With levels alone",),
            # Clustering matters when villages were sampled and effects differ across them.
            "RCT-02": ("if the villages were themselves sampled",),
            # Few papers name compliers, but most effects can differ across people.
            "IV-04": ("unless the paper assumes one constant effect",),
            # Clustering by a discrete running variable is an error with many values too.
            "RD-05": ("or the running variable is discrete",),
            # With treated shares of 0.2 and 0.8, two unlike strata give a gap of 0.6 without any effect.
            "RCT-04": ("The raw difference in means then picks up differences between strata",),
            # The bounds are for people observed under either assignment.
            "RCT-03": ("people who would respond in either arm",),
            # Volunteers in one factory talk to each other. An unclear direction does not remove the problem.
            "RCT-06": ("as workers in one factory do", "or why it is unclear"),
            # A weekly message that urges saving can raise reported saving by itself.
            "RCT-07": ("change what people report, even when both arms get the same questions", "expect an employer"),
            # People who lose their job have no wage, whatever group they started in.
            "RCT-09": ("earnings, not an hourly wage",),
        }
        spares = {
            "LP-01": ("ask for them in a minor comment at most",),
            "LP-05": ("Persistence alone is not enough", "usually needs them less",
                      "HAC errors already reported are not an error"),
            "LP-06": ("A constant threshold does not raise this point",),
            "LP-07": ("Leaving the main outcome unrestricted is not a defect", "only when the band is of this kind"),
            "LP-08": ("clearly labelled 68 percent band is not a finding", "so do not assume the direction",
                      "needs neither if every confidence interval there is on that side of zero"),
            # For equal-sized pairs, CR2 gives the paired standard error. With group sizes 7, 1, 1 and 1 it is too small.
            "RCT-02": ("are usually sound; CR2 and the bootstrap can still fail if one group dominates its stratum",
                       "with pairs the jackknife is much too wide",),
            "SC-05": ("ask for that wording, not for another test", "every possible set of units) was equally likely"),
            # A realized average of zero can hide opposite period means.
            "SS-02": ("unless the expected shock is zero in every period", "With few, randomization inference can work"),
            # A conviction that lengthens the case moves processing time with exclusion intact.
            "EX-04": ("ask whether the decision alone explains it",),
            # Shared shocks alone do not call for it when each case has its own draw.
            "EX-05": ("A coarser level needs a reason",),
            # Covariates matter again when weights are fixed in advance or set on held-out periods.
            "SC-04": ("set by regression or the fit to those outcomes",),
        }
        for group in (finds, spares):
            for name, phrases in group.items():
                for phrase in phrases:
                    with self.subTest(name, phrase=phrase):
                        self.assertIn(phrase, bodies[name])
        trials = lenses()["rct"]
        facts = trials.split("\n## Required design facts\n", 1)[1].split("\n## ", 1)[0]
        for fact in ("how participants were recruited", "after their group was assigned", "how the draw was made", "numbers were fixed in advance",
                     "contact between arms", "who could see the answers"):
            with self.subTest(fact):
                self.assertIn(fact, facts)
        limits = trials.split("\n## Do not overclaim\n", 1)[1]
        self.assertIn("Do not read equal arms, or silence about recruitment or the draw, as a failure", limits)
        general = (REFERENCES / "inference-audit.md").read_text(encoding="utf-8")
        self.assertIn("Do not carry the size of that correction over to two-stage least squares", general)

    def test_clustering_advice_covers_both_views_of_uncertainty(self) -> None:
        text = (REFERENCES / "inference-audit.md").read_text(encoding="utf-8")
        advice = text.split("\n### Dependence and clustered inference\n", 1)[1].split("\n### ", 1)[0]
        for phrase in (
            # Design-based: random sampling and independent assignment settle the level.
            "correlated residuals are not a reason to cluster",
            # Model-based: shared shocks matter through the regressor unless fixed effects absorb them.
            "whether regressor times error is correlated across units",
            "usually cause that only if the regressor also moves together within the group, and not if fixed effects absorb them",
            # A trial in chosen villages must not be told to cluster on the village because effects could vary.
            "but as a rule only if the groups are a sample and the claim covers the ones not drawn",
            # Ordinary panels: the views share a minimum and can differ above it.
            "When treatment lasts, as in most panels, both views support the same minimum",
            "a lasting state policy calls for the state, not the state-year",
            "Treatment drawn afresh each period can be an exception",
            "as in a firm-by-year panel, cluster at least on the unit",
            "ask rather than call it an error",
        ):
            with self.subTest(phrase):
                self.assertIn(phrase, advice)
        self.assertIn("The check assumes independent observations", text)
        # With two equal arms the difference in means is enough, so most trials should not draw this comment.
        self.assertIn("unless there are two equal arms (within every block, if there are blocks), usually a studentized statistic", text)
        self.assertIn("raise this only if a claim rests on that test alone", text)


if __name__ == "__main__":
    unittest.main()
