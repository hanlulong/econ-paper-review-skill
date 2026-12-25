# Instrumental-Variables Lens

Load this lens only when an instrument identifies a headline empirical or structural claim. Use the generic empirical or structural branch first.

## Scope

Distinguish single from multiple instruments, one from multiple endogenous variables, just- from overidentification, linear from nonlinear models, and clustered or heteroskedastic settings. For shift-share constructions and examiner or judge designs, load [shift-share.md](shift-share.md). For proxy SVARs and local projections with an instrument, load [lp-svar.md](lp-svar.md).

## Required design facts

Record:

- instrument construction and variation;
- endogenous variables, first stage, and reduced form;
- target parameter and population;
- just-/overidentification and number of instruments/endogenous variables;
- independence/exogeneity argument;
- exclusion channels;
- monotonicity, sign, or rank conditions relevant to interpretation;
- error structure, clustering, and weak-identification procedure.

If these cannot be reconstructed, use `inconclusive_from_text` and identify exactly what is needed to interpret the headline result.

## Conditional checks

### IV-01 — The instrument identifies the claimed object

**Trigger:** every design in this lens. Map instrument variation to the treatment margin and target population. Check whether the reported interpretation exceeds a local, marginal, or selected estimand. For heterogeneous effects, ask who changes treatment because of the instrument and whether the policy claim applies to that group.

If the paper claims an average effect for compliers and controls for covariates, ask whether the instrument is independent only given those covariates and whether they enter flexibly enough. Two-stage least squares with additive controls generally weights some effects negatively unless the average of the instrument given the controls is modeled correctly. Possible remedies are a specification (RESET) test of the instrument on the covariates, a flexible estimate beside the linear one, or wording without the complier claim. The point does not arise when the instrument is assigned independently of the covariates, when the only controls are a full set of cells such as strata, when assignment within those cells does not depend on the additional covariates, when the paper defends its model for the instrument, or when it states the classical model instead: one constant effect and an outcome that is linear in the controls.

### IV-02 — Relevance and inference are design-appropriate

**Trigger:** every design in this lens. Inspect the first-stage object appropriate to the model, not merely whether an F statistic is printed. Determine whether conventional Wald/t-ratio inference is credible or whether weak-identification-robust confidence sets or tests are needed.

The Lee–McCrary–Moreira–Porter `104.7` result concerns conventional 5 percent t-ratio inference in a single-IV model. Do not use it as a universal strength cutoff, do not compare Stock–Yogo critical values mechanically to a Kleibergen–Paap statistic, and do not assume one diagnostic covers multiple endogenous regressors or nonstandard errors.

With one instrument, an Anderson–Rubin interval that uses the design's covariance is valid at any first-stage strength. Do not recommend selecting specifications by the first-stage F, because that selection distorts the reported estimates. Whether such an interval should be routine is debated: Andrews, Stock, and Sun recommend reporting it regardless of the F, while Angrist and Kolesár find conventional intervals usually reliable with one instrument. Its absence is not a defect by itself.

Possible remedies include reporting the correct first-stage diagnostic, weak-ID-robust Anderson–Rubin or conditional-likelihood-ratio-style inference where supported, or narrowing claims when the data are weakly informative.

### IV-03 — Independence and exclusion survive plausible channels

**Trigger:** every design in this lens. Name the strongest direct channel, common cause, or selection mechanism linking the instrument to the outcome outside the endogenous variable. Evaluate timing, institutional evidence, balance, reduced-form patterns, negative controls, and mechanism evidence.

Placebos, balance, and overidentification tests can challenge specific violations; they do not prove exclusion. Ask for the smallest test that discriminates the paper's channel from the credible alternative.

### IV-04 — Monotonicity, sign, and interpretation are coherent

**Trigger:** the estimate is read as an effect on compliers, on marginal units, or on a policy-relevant group. Determine which units or margins respond, whether sign reversals or defiers are substantively plausible, and whether first-stage stability across relevant groups informs the interpretation. Do not require subgroup first stages without a paper-specific reason.

### IV-05 — Many-instrument or multiple-endogenous-variable branch

**Trigger:** more instruments than endogenous variables, or more than one endogenous variable. Inspect instrument count relative to information, overfitting, concentration across endogenous variables, bias toward OLS, and whether the reported diagnostic has the claimed interpretation. Recommend LIML, jackknife, regularization, pruning, or alternative inference only when justified by the actual configuration.

## Do not overclaim

- Do not treat `F > 10` or `F > 104.7` as a universal pass/fail rule.
- Do not call exclusion “tested” by a Hansen J statistic, balance table, or placebo.
- Do not infer monotonicity failure merely from heterogeneous first stages.
- Do not hard-code judge-leniency, shift-share, or proxy-SVAR demands into every IV review; their gates apply only to those designs.
- Downgrade or dismiss the concern when the paper uses design-appropriate weak-ID-robust inference and keeps interpretation within the identified object.

## Verified canonical sources

- David S. Lee, Justin McCrary, Marcelo J. Moreira, and Jack Porter (2022), “Valid t-Ratio Inference for IV,” *American Economic Review*. [AEA record](https://www.aeaweb.org/articles?id=10.1257/aer.20211063). Supports F-dependent t-ratio adjustments in the single-IV setting and the conditional scope of the `104.7` result. Verified 2026-07-11.
- Christine Blandhol, John Bonney, Magne Mogstad, and Alexander Torgovitsky, “When Is TSLS Actually LATE?” *Review of Economic Studies*, accepted manuscript (April 2026). [Manuscript](https://www.restud.com/wp-content/uploads/2026/04/MS32417manuscript.pdf). Supports the covariate condition and repairs in IV-01. Verified 2026-12-24.
- Isaiah Andrews, James Stock, and Liyang Sun (2019), “Weak Instruments in Instrumental Variables Regression: Theory and Practice,” *Annual Review of Economics* 11: 727–753. [Author version](https://par.nsf.gov/servlets/purl/10142670). Supports Anderson–Rubin intervals with one instrument and the warning against screening on F. Verified 2026-12-24.
- Joshua Angrist and Michal Kolesár (2024), “One Instrument to Rule Them All: The Bias and Coverage of Just-ID IV,” *Journal of Econometrics* 240(2): 105398. [arXiv version read](https://arxiv.org/pdf/2110.10556). Supports the other side of that debate. Verified 2026-12-24.

Use general IV logic from the reconstructed design. Add further named sources only after live verification for the exact IV variant.
