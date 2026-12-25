# Synthetic Control Lens

Load this lens only when a headline effect compares one or a few treated units with a weighted average of untreated units chosen to match earlier outcomes. It covers the original method, demeaned and augmented versions, designs with several adoption dates, and synthetic difference-in-differences. Use the generic empirical branch first.

## Scope

With many treated units and many controls, the usual questions about comparison groups and clustering in [did.md](did.md) matter as well. With one treated unit they mostly do not: clustered errors and event-study pre-trend tests are not the standard here.

## Required design facts

Record:

- the treated unit or units, the date of treatment, and any earlier announcement;
- the donor pool, how it was chosen, and which donors receive weight;
- the number of periods before and after treatment;
- the variables matched, including which earlier outcomes, and how they were weighted;
- the fit before treatment, in the units of the outcome;
- the version of the estimator and the method of inference.

If a material fact is missing from the tables, plots, and appendix, classify the judgment `inconclusive_from_text`.

## Conditional checks

### SC-01 — Fit before treatment

**Trigger:** every design in this lens. Compare the gap before treatment with the estimated effect and with the normal movement of the outcome. The authors of the method advise against using it when the fit is poor. With imperfect fit the estimate is generally biased if treatment is related to unobserved factors, even with a long earlier period. A close fit over a short earlier period is weak evidence too: with few periods, noisy outcomes, or many donors, the weights can match noise. Look for the plot, a fit statistic, the gaps in the last periods before treatment, which an average can hide, and a check on earlier periods left out of the fitting. Repairs: that check, a demeaned or augmented version beside the original, or a narrower claim. Even a perfect fit cannot separate the policy from another event that hit the treated unit, but not its donors, at the same time; raise this only if you can name one.

### SC-02 — Who is in the donor pool

**Trigger:** every design in this lens. Donors should not have adopted a similar policy, had large shocks of their own, or been affected by the treated unit's policy, for example by losing firms or workers to it. Look for the rule used to choose them, the events in the donors with the most weight, and any flows between them and the treated unit that the paper reports. With weights held fixed, the error is minus the donor's weight times its response: with a positive weight, a policy that hurts a donor makes a gain look larger and a loss look smaller; a negative weight reverses this. State the direction, count only the change from earlier flows, and keep the comment conditional if the donor's response is not shown. Repairs: drop doubtful donors, and show the estimate and the fit leaving out each weighted donor in turn. If the estimate moves and the fit does not, ask what happened in that donor; if the fit worsens, show both estimates.

### SC-03 — A plausible average, not only a matching one

**Trigger:** donors differ greatly from the treated unit, or the treated unit is more extreme than all of them. An average of very unlike places can match past outcomes and still be a poor guide to what would have happened, because outcomes need not vary in proportion to characteristics. A unit outside the range of the donors cannot be matched exactly by an average with no negative weights. Look for a table that compares the treated unit, its synthetic version, and the main donors. Repairs: limit the pool to similar units, or match changes from the pre-treatment mean and say what that assumes.

### SC-04 — Choices that could move the result

**Trigger:** the matched variables, earlier outcomes, or sample are chosen without a stated reason. Trying many combinations makes a significant result easy to find. Look for a small set of reasonable alternatives and whether the conclusion holds across them. One choice has a cost either way. Matching on many earlier outcomes leaves less room for searching, but matching on all of them, with variable weights set by regression or the fit to those outcomes, gives the other matched variables no practical weight. Raise the second point only if the paper did this and matched on other variables too.

### SC-05 — What placebo inference can show

**Trigger:** the paper reports a p-value, rank, or interval from placebo estimates. The usual procedure applies the method to each donor, computes one statistic per unit, such as the average effect or the ratio of error after treatment to error before, and ranks the treated unit. Check three things.

- *The count.* With one of N units treated, the smallest possible p-value is 1/N, so fewer than 20 units cannot reach 5 percent. With several treated at once, count the possible sets: two of ten make 45. Periods do not add units: 10 donors over 20 quarters give 10 placebos, not 200, and the treated unit's average must not be ranked against single quarters of the donors. A leave-two-out test can print a value below 1/N. Its proven limit on false positives at such levels is still 1/N, although the rate in its authors' simulations was lower. The value is suggestive, not exact; ask for that wording, not for another test.
- *Donors that fit poorly.* When raw gaps are ranked, dropping these donors is common, and keeping them all is cautious if the treated unit fits better than they do. The ratio also handles them, but an unusually close fit before treatment then makes the treated unit look more extreme.
- *The wording.* The p-value is exact, as a test of no effect at all, when every unit (with several treated, every possible set of units) was equally likely to be treated and the same estimates would be ranked whichever one was. Dropping donors by the treated unit's fit breaks the second condition. Equal chances are rare, so the rank is usually a comparison with a benchmark, and econometricians disagree on how far to trust it.

Repairs: report the rank and number of units, describe the result as unusual relative to the donors, or add inference based on variation over time. The last needs errors that behave alike before and after treatment, and many more periods before it than after.

### SC-06 — Timing and a short period after treatment

**Trigger:** possible anticipation, effects measured from a base period, few periods after treatment, or an effect that builds slowly. List when the policy was promised, proposed, adopted, and started. No period in which people could already react belongs in the fitting window or the base period. Subtracting the gap in such a base period puts the early reaction into every later effect with the opposite sign: a dip from postponed hiring makes a later gain look larger. Look for an estimate that sets the treatment date earlier: the paths should still agree until the true date. If they part before it, either people anticipated the policy or the comparison is poor. Such a test says nothing about anticipation if it stops before people could react. With one or two later periods, compare the gap with ordinary gaps before treatment, and do not read a small estimate as no effect when the policy needs time. Repairs: end the fitting window and the base period before the first date on which people could react, and show the gaps without the base adjustment; or limit the claim to the horizon observed. If that date is uncertain, take the earlier one: periods with no reaction then only show effects near zero.

### SC-07 — Newer versions and several treated units

**Trigger:** synthetic difference-in-differences, augmented synthetic control, or several adoption dates.

- *Synthetic difference-in-differences* also weights periods and removes fixed differences between units. Its bootstrap and jackknife errors are designed for many treated units, and the jackknife is undefined with one. The placebo alternative relies on treated and control units being equally noisy. Check that the method fits the number of treated units.
- *Augmented synthetic control* corrects remaining gaps with an outcome model and may use negative weights, which extrapolate beyond the donors. Ask how far the corrected and uncorrected estimates differ.
- *Several adoption dates:* a good average fit can hide poor fits for single units, and the reverse. Look for both. A later adopter can be a donor only until people there adopt or react.

## Do not overclaim

- Do not demand clustered errors, a conventional significance level, or a pre-trend test with one treated unit. Do question a paper's own claim of 5 percent significance when its placebos cannot reach that level.
- Do not ask for more donors or a longer earlier period when none exist. More donors can make overfitting worse.
- Do not treat weight on only a few donors as a defect. It is normal and makes the comparison easier to judge.
- Do not require a newer version when the original fits well; the estimates should then be similar.
- Do not read a middling placebo rank as proof of no effect, or a top rank as proof of one.
- Dismiss concerns about fit and donors if the paper shows good fit, a defensible pool, and an estimate that survives dropping donors.

## Verified canonical sources

All verified 2026-12-24 or 25. Where a working-paper version was read, the link leads to it.

- Alberto Abadie (2021), “Using Synthetic Controls: Feasibility, Data Requirements, and Methodological Aspects,” *Journal of Economic Literature* 59(2): 391–425. [AEA record](https://www.aeaweb.org/articles?id=10.1257/jel.20191450). Supports SC-01 to SC-03, SC-05, and SC-06. A [2026 correction](https://www.aeaweb.org/articles/materials/26218) fixes labels in three figures and a table note, not results (verified 2026-12-25).
- Alberto Abadie, Alexis Diamond, and Jens Hainmueller (2010), “Synthetic Control Methods for Comparative Case Studies: Estimating the Effect of California’s Tobacco Control Program,” *Journal of the American Statistical Association* 105(490): 493–505. [Journal version](https://economics.mit.edu/sites/default/files/publications/Synthetic%20Control%20Methods.pdf). Supports one placebo per unit and the handling of poor fits in SC-05, and moving the treatment date to the first possible reaction in SC-06 (verified 2026-12-25).
- Alberto Abadie and Jaume Vives-i-Bastida (2022), “Synthetic Controls in Action.” Since published in *Advances in Economics and Econometrics* (2025). [arXiv](https://arxiv.org/pdf/2203.06279). Supports small donor pools, held-out checks, and overfitting.
- Bruno Ferman and Cristine Pinto (2021), “Synthetic Controls with Imperfect Pretreatment Fit,” *Quantitative Economics* 12(4): 1197–1221. [arXiv version](https://arxiv.org/pdf/1911.08521). Supports bias under imperfect fit, the demeaned version, and other events (SC-01).
- Bruno Ferman, Cristine Pinto, and Vitor Possebom (2020), “Cherry Picking with Synthetic Controls,” *Journal of Policy Analysis and Management* 39(2): 510–532. [Working paper](https://mpra.ub.uni-muenchen.de/85138/1/MPRA_paper_85138.pdf). Supports the search problem in SC-04. The authors advise against using only a few earlier outcomes and suggest showing several versions. They also note that the ratio test rejects too often when the treated unit is chosen for its close earlier fit (SC-05).
- Ashok Kaul and coauthors (2022), “Standard Synthetic Control Methods: The Case of Using All Preintervention Outcomes Together With Covariates,” *Journal of Business & Economic Statistics* 40(3): 1362–1376. [Working paper](https://mpra.ub.uni-muenchen.de/83790/1/MPRA_paper_83790.pdf). Supports the point in SC-04 about other matched variables.
- Jinyong Hahn and Ruoyao Shi (2017), “Synthetic Control and Inference,” *Econometrics* 5(4): 52. [Journal version](https://www.mdpi.com/2225-1146/5/4/52/pdf). Lihua Lei and Timothy Sudijono (2025), “Inference for Synthetic Controls via Refined Placebo Tests.” [arXiv](https://arxiv.org/pdf/2401.07152). Support the limits of placebo tests in SC-05.
- Victor Chernozhukov, Kaspar Wüthrich, and Yinchu Zhu (2021), “An Exact and Robust Conformal Inference Method for Counterfactual and Synthetic Controls,” *Journal of the American Statistical Association* 116(536): 1849–1864. [arXiv version](https://arxiv.org/pdf/1712.09089). Supports inference over time.
- Dmitry Arkhangelsky and coauthors (2021), “Synthetic Difference-in-Differences,” *American Economic Review* 111(12): 4088–4118. [arXiv version](https://arxiv.org/pdf/1812.09970). Eli Ben-Michael, Avi Feller, and Jesse Rothstein (2021), “The Augmented Synthetic Control Method,” *Journal of the American Statistical Association* 116(536): 1789–1803. [arXiv version](https://arxiv.org/pdf/1811.04170). The same authors (2022), “Synthetic Controls with Staggered Adoption,” *Journal of the Royal Statistical Society, Series B* 84(2): 351–381. [arXiv version](https://arxiv.org/pdf/1912.03290). Support SC-07.
