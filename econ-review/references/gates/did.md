# Difference-in-Differences Lens

Load this lens only when a headline claim uses a difference-in-differences or event-study design. Use the generic empirical branch first.

## Scope

Activate after determining whether treatment timing is simultaneous or staggered, absorbing or reversible, and whether the data are panel or repeated cross-sections. Do not raise staggered-timing or forbidden-comparison critiques when all treated units adopt a binary, lasting treatment at one date and the controls stay untreated, however many periods the panel has. Time-varying controls and changing composition can still matter there (DID-03). When treatment can switch off, record what the paper assumes about the lasting effect of past treatment.

This lens produces candidate findings, not a verdict or a mandatory robustness list.

## Required design facts

Before judging, record:

- target ATT or other estimand and its aggregation;
- treatment cohorts, timing, reversals, anticipation window, and spillovers;
- comparison units at each event time;
- maintained parallel-trends condition, conditional variables, and overlap;
- estimator, weights/aggregation, base period, and event-time window;
- inference level implied by assignment and sampling.

If a material fact is missing, first classify the relevant judgment `inconclusive_from_text`. Raise a reporting finding only when the missing fact blocks evaluation of a headline claim.

## Conditional checks

### DID-01 — Estimand, comparisons, and estimator agree

**Trigger:** multiple periods or treatment cohorts.

Inspect which units serve as controls, how cohort-time effects are aggregated, and whether already-treated observations enter comparisons. Ask whether treatment-effect heterogeneity or dynamics can make the reported coefficient differ from the target effect.

Do not automatically demand a decomposition. A modern group-time, imputation, interaction-weighted, or otherwise design-compatible estimator is evidence to evaluate, not an automatic pass. A conventional TWFE coefficient is not automatically invalid; show the material comparison or weighting problem for this design.

With one adoption date and controls that stay untreated, already-treated units never serve as controls. What remains under this check is how a single coefficient averages effects over the post-treatment window. Whether the controls are a good comparison is still a question for DID-02.

Possible remedies include clarifying the estimand, re-aggregating compatible cohort-time effects, presenting a diagnostic decomposition when informative, or narrowing interpretation.

When every unit is eventually treated (a universal rollout), record the last-treated cohort and the calendar periods and event horizons that still have a valid not-yet-treated comparison. There is no never-treated group, so never recommend never-treated controls, and note that not-yet-treated comparisons disappear once the last cohort is treated. Ask how the paper identifies effects at those later horizons and in the final periods, and whether the headline aggregation leans on them.

### DID-02 — Parallel trends and anticipation burden

**Trigger:** the causal interpretation relies on untreated potential-outcome trends.

Inspect the institutional argument, pre-treatment outcome dynamics, group composition, differential shocks, anticipation, spillovers, and whether covariates are predetermined. Treat insignificant pre-period coefficients as neither proof nor failure by themselves; assess power and the confounding pattern that would threaten the estimate.

Sensitivity analysis is useful when it quantifies a plausible violation and the data contain informative pre-periods. Do not demand one mechanically when the design or pre-period structure cannot support it.

### DID-03 — Conditioning and sample stability

**Trigger:** conditional parallel trends, changing composition, time-varying controls, or selective observation.

Determine whether controls are predetermined, whether treatment affects observation or group membership, and whether overlap exists in the comparison sample. Treat a time-varying control that treatment can move (investment, employment, prices, take-up, or any plausible channel) as a bad control: conditioning on it can absorb part of the effect and bias the remainder. Check in particular whether the paper reads that control's coefficient, or the change in the treatment coefficient when it is added, as evidence about the mechanism; that inference needs a mediation design, not a covariate. Recommend weighting, outcome-regression, doubly robust, trimming, or bounding approaches only when they address the actual conditioning problem.

### DID-04 — Dynamic presentation supports the claim

**Trigger:** event-study or dynamic-effect language.

Verify base period, omitted leads/lags, cohort composition by event time, simultaneous confidence needs, bins, and whether the plotted object matches the headline estimand. Without never-treated units, a fully dynamic specification with unit and period fixed effects is not identified: a linear trend in event time is absorbed by the fixed effects. It needs at least one normalization beyond the usual reference period (for example two pre-periods set to zero) or a restriction such as binning the endpoint horizons, which assumes effects stop changing after that horizon. Trimming the sample to a window around the event does not remove the problem. Check which restriction the paper imposes, whether it is stated, and whether it rests on a no-anticipation or parallel-trends argument rather than an ad hoc choice; imposing those assumptions directly, as imputation estimators do, is the systematic alternative. Distinguish evidence of anticipation from low power, compositional changes, or normalization artifacts.

Record how the pre-period coefficients are built: consecutive short differences, long differences from one base period, or, for imputation estimators, differences from the earliest periods. Several popular estimators build pre- and post-period coefficients differently by default, so the plot can show a kink or jump at the treatment date when there is no effect and the groups simply drift apart. Judging the effect by comparing the two sides of such a plot, or feeding both sides into a sensitivity analysis, can then mislead. The default pre-period coefficients of an imputation estimator remain a valid test of parallel trends before treatment, and the asymmetry does not by itself threaten the post-period estimates. If the claim leans on the look of the plot, ask for one base period throughout or, for imputation estimators, for a separate pre-trend plot or a symmetric companion plot. Do not ask when short differences are used to look for anticipation.

Does the static or headline estimate lie within the range of the plotted dynamic and cohort estimates? Report the numbers. If it does not, check whether the normalization, the horizon window, or the comparison group explains the gap, and raise the point only if a gap remains.

### DID-05 — Inference matches assignment and serial dependence

**Trigger:** treatment varies at an aggregate level or outcomes are serially correlated.

Audit the clustering or randomization level from the design, number and balance of clusters, treated-cluster count, and time dependence. Do not use a universal cluster-count cutoff. Ask whether the chosen inference remains credible in the observed configuration and whether a design-appropriate alternative changes the conclusion. Do not request clustering above the level at which assignment or sampling is independent without a stated reason, and see [inference-audit.md](../inference-audit.md) for few treated clusters.

### DID-06 — Dose and exposure designs

**Trigger:** the headline is a slope in treatment intensity, dose, or exposure.

Separate the effect of receiving a given dose from the effect of a higher dose instead of a lower one. The first needs parallel trends in untreated outcomes. The second also needs an assumption about how treated outcomes would compare across dose groups, and flat pre-trends say nothing about that extra part. Record whether there is an untreated or lowest-dose group and whether the paper states the stronger assumption. Possible remedies are effects by dose bin against the untreated group, or wording that stops short of a dose response. The design is not invalid because it uses a two-way fixed-effects slope.

### DID-07 — Triple differences

**Trigger:** a third difference carries the claim.

Look for the trend condition in words: the gap between eligible and ineligible groups would have moved in parallel across treated and untreated places. When that condition holds only after conditioning on covariates, subtracting one difference-in-differences from another is generally not valid. With staggered adoption, pooling all not-yet-treated units as controls can also bias the estimate, even without covariates. With one adoption date and no covariates needed for identification, the simple difference of two differences is fine.

### DID-08 — The scale of the outcome

**Trigger:** the sign or existence of the effect could depend on using logs, levels, or rates.

Parallel trends in levels and in logs are different assumptions, and both hold together only under stronger conditions. Ask why the chosen scale is the right one when the other scale could change the conclusion. Do not ask when treatment is as good as random or when both versions already agree.

## Do not overclaim

- Do not call negative weights material without establishing that the estimator and treatment timing permit them and that heterogeneity could affect the headline object.
- Do not equate a visible pre-trend with automatic failure or flat pre-coefficients with proof.
- Do not call an estimator wrong because its default plot is asymmetric.
- Do not prescribe a software package as the fix.
- Do not require every modern estimator. Prefer the smallest analysis that distinguishes the live threat.
- Downgrade or dismiss the concern if the appendix already maps comparisons, reports a design-compatible estimand, and shows the conclusion is stable under a relevant alternative.

## Verified canonical sources

- Andrew Goodman-Bacon (2021), “Difference-in-Differences with Variation in Treatment Timing,” *Journal of Econometrics*. [DOI record](https://doi.org/10.1016/j.jeconom.2021.03.014). Supports the 2×2 comparison decomposition and the need to understand timing-group comparisons. Verified 2026-07-11.
- Jonathan Roth (2022), “Pretest with Caution: Event-Study Estimates after Testing for Parallel Trends,” *American Economic Review: Insights*. [AEA record](https://www.aeaweb.org/articles?id=10.1257/aeri.20210236). Supports low-power and conditioning concerns around pre-trend tests. Verified 2026-07-11.
- Ashesh Rambachan and Jonathan Roth (2023), “A More Credible Approach to Parallel Trends,” *Review of Economic Studies*. [Journal record](https://doi.org/10.1093/restud/rdad018). Supports sensitivity analysis under structured deviations from parallel trends. Verified 2026-07-11.
- Kirill Borusyak, Xavier Jaravel, and Jann Spiess (2024), “Revisiting Event-Study Designs: Robust and Efficient Estimation,” *Review of Economic Studies* 91(6): 3253–3285. [DOI record](https://doi.org/10.1093/restud/rdae007). Supports the under-identification of fully dynamic specifications without never-treated units, that it persists in samples trimmed to an event window, and the imputation estimator (Proposition 1, Section 3 and Appendix A.3 of the arXiv version, 2108.12419). Verified 2026-11-06.
- Jonathan Roth (2026), “Interpreting Event-Studies from Recent Difference-in-Differences Methods,” *Japanese Economic Review* 77(2): 275–288. [arXiv version read](https://arxiv.org/pdf/2401.12309). Supports the asymmetric construction of leads and lags, its consequences for visual checks, and the repairs in DID-04. Verified 2026-12-24.
- Brantly Callaway, Andrew Goodman-Bacon, and Pedro Sant'Anna (2026), “Difference-in-Differences with a Continuous Treatment,” *American Economic Review* 116(12): 4437–4483. [arXiv version read](https://arxiv.org/pdf/2107.02637). Supports DID-06. Verified 2026-12-24.
- Marcelo Ortiz-Villavicencio and Pedro Sant'Anna (2025), “Better Understanding Triple Differences Estimators,” working paper. [arXiv](https://arxiv.org/pdf/2505.09942). Supports DID-07. Verified 2026-12-24.
- Jonathan Roth and Pedro Sant'Anna (2023), “When Is Parallel Trends Sensitive to Functional Form?” *Econometrica* 91(2): 737–747. [arXiv version read](https://arxiv.org/pdf/2010.04814). Supports DID-08. Verified 2026-12-24.
- Andrew Baker, Brantly Callaway, Scott Cunningham, Andrew Goodman-Bacon, and Pedro Sant'Anna (2026), “Difference-in-Differences Designs: A Practitioner's Guide,” *Journal of Economic Literature* 64(2): 498–557. [arXiv version read](https://arxiv.org/pdf/2503.13323). Supports the treatment of reversals, triple differences, and outcome scale. Verified 2026-12-24.

Use these sources to frame questions, not to imply that every DiD paper must run every associated procedure.
