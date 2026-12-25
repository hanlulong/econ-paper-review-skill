# Local Projections, VAR, and Structural VAR Lens

Load this lens only when a headline claim is an impulse response, a multiplier, or a historical decomposition estimated from time-series or panel data by local projections, a vector autoregression, or a structural VAR. Use the macro and empirical branches first. Responses computed from a calibrated or estimated equilibrium model belong to the structural branch.

## Scope

Separate two questions. Identification asks why the shock is a shock. Estimation asks how its effects are traced out. Local projections and VARs differ only on the second: with enough lags they estimate the same responses. A paper that reports forecasts alone does not need this lens. Check any outside instrument's strength (IV-02 in [iv.md](iv.md)).

## Required design facts

Record:

- the shock: observed series, instrument, timing restriction, long-run, sign, or narrative restriction, or changes in volatility;
- the variables, frequency, sample, number of periods, and transformations;
- the lags and other controls, and for how many periods ahead responses are reported;
- the size, sign, and units of the shock, and whether responses are cumulated;
- the type and level of the intervals, and for Bayesian work the prior;
- the definition and timing of any state, such as recession or high debt.

If a material fact is missing after checking the figure notes and appendix, classify the judgment `inconclusive_from_text`.

## Conditional checks

### LP-01 — The shock is a surprise

**Trigger:** an observed or constructed shock, or an instrument for one. Ask whether earlier public information predicts it, and whether other news arrived at the same time. High-frequency monetary policy surprises, for example, have been found to be correlated with data published before the announcement. Look for a regression of the shock on earlier data. The dates of the largest shocks help to judge other news; if the paper leaves them out, ask for them in a minor comment at most. The responses use what the controls leave of the shock, so controlling for the predictors is one repair; the others are that regression and the response to the unpredicted part. Say which result is at stake: in the monetary policy example, removing the predictable part left the effects on asset prices largely unchanged but enlarged those on the economy.

### LP-02 — The identifying assumption is defended as economics

**Trigger:** a causal reading of the responses. For timing restrictions, ask which variables cannot react within the period and whether that is believable at the paper's frequency. Identification from changes in volatility or non-normal errors leans on the model being linear; when it is not, the estimate can be nonzero with no true effect. Repairs: an argument for the restriction, a plausible alternative restriction, or predictive wording.

### LP-03 — The VAR contains enough information to recover the shock

**Trigger:** a structural VAR, a proxy VAR that uses an outside instrument for VAR residuals, or local projections that get the shock from a timing restriction. All three assume that the shock can be recovered from current and past values of the included variables. This can fail when people learn of a policy, such as a tax change, before it appears in the data. Local projections with an outside instrument, or a VAR with it ordered first, do not need this for relative responses if, given the lags included, the instrument is related only to the current shock of interest, not to earlier shocks (or later ones, if it uses later data). Look for forward-looking variables or a discussion of news. Repairs: either alternative with such an instrument, or added variables that carry the news. Do not raise this for a local projection on an observed shock.

### LP-04 — VAR intervals at longer horizons

**Trigger:** the headline rests on the interval, not only the point estimate, from a VAR at horizons well beyond its number of lags. Small errors in the lag structure can make such intervals too narrow, and standard lag tests may not detect it. Accept either a local-projection interval at the same horizons or a VAR with enough lags that its interval is about as wide. This is a recent recommendation from one group of authors and practice has not settled. They also find that VARs with few lags often give more accurate point estimates, so do not criticize those on this ground.

### LP-05 — Standard errors and small-sample bias in local projections

**Trigger:** every local projection.

- *Standard errors, in a sample of any length.* Look for lags of the outcome and the shock among the controls. With these included, heteroskedasticity-robust errors usually do as well as or better than autocorrelation-corrected (HAC) ones at each single horizon. Without them, robust errors can be much too small when the shock is correlated over time; ask for the lags. An unpredictable shock that explains little of the outcome usually needs them less, unless its volatility persists. HAC errors already reported are not an error, and can be safer if the shock's sign strongly moves later volatility. This is for a single time series. In a panel, choose the level from [inference-audit.md](../inference-audit.md), and remember that a shock common to all units usually leaves them dependent within a period, as other common shocks stay in the errors.
- *Bias, only when persistent variables come with few time periods, or with horizons that are long for the sample.* Persistence alone is not enough. Monthly data do not remove the problem, as they tend to be more persistent. The responses are then biased, toward zero when they share one sign across horizons, and adding more countries or firms need not help. Repairs: a bias correction, or less weight on the longest horizons.

### LP-06 — Responses that depend on the state of the economy

**Trigger:** different effects claimed for recessions, high debt, or the lower bound on interest rates. Look for three things.

- *How the state is built*, not only how it is dated. A lagged state still uses later data if it compares a variable with a trend fitted to the whole sample, as with the standard two-sided Hodrick-Prescott filter, or with a centered moving average. Changing the smoothing parameter does not answer this. In one fiscal study, replacing a centered average with a backward-looking one changed which state showed the larger response. Ask for the new estimate; do not assert which way it will move. A constant threshold does not raise this point.
- *How large the shocks discussed are.* If macroeconomic shocks move the state, state-dependent local projections recover the response to a very small shock, not to a large one. Size means standard deviations of the shock, not of the variable it moves. In one model fitted to fiscal data, the error in two-year and four-year cumulative multipliers was at most 4 percent for a shock of one standard deviation and reached 18 percent for five.
- *An interval on the difference between states*, not only on each state.

Repairs: for the first point, a trailing average, a one-sided filter, or a threshold fixed in advance; for the second, a claim limited to small shocks, a state set by outside events, or a model in which the state can change.

### LP-07 — Sign and narrative restrictions

**Trigger:** the shock is identified by sign, narrative, or other restrictions that allow a range of responses. Ask first which other shocks, or mixtures of shocks, would produce the same signs, and how the paper rules them out. In monetary policy models, for example, a mixture of demand and supply shocks can pass the signs used for a policy tightening. Read the responses left unrestricted, and compare them with any other design in the paper, for signs of such a shock. If the signs do not separate the shocks, similar results from another method do not show that both measure the same shock. Leaving the main outcome unrestricted is not a defect; restricting its sign would assume the answer. Repairs: a further restriction that separates the shocks, sign patterns for both that cannot both hold, an outside instrument, or wording that admits the mixture.

Then look at the width of the range. Many responses fit the data equally well, so percentiles of accepted draws, even if called a confidence band, depend on the prior over that range. How serious this is remains debated: some authors warn that the usual prior is informative by accident, and others show that it need not be and that it matters little when the range is narrow. Ask for the prior implied for the responses only when the band is of this kind, the range is wide, and the conclusion depends on it. Medians of separate responses can come from different models; if a claim combines them, as in a ratio or decomposition, ask whether one admissible model supports it.

### LP-08 — Units, multipliers, and bands

**Trigger:** a magnitude, a multiplier, a sum over horizons, or a statement about the whole path. Check the shock size, the units, and the level of the bands. A clearly labelled 68 percent band is not a finding; reading it as a 95 percent interval is. Then check what the claim needs:

- *A cumulative multiplier* divides the summed response of output by the summed response of spending over the same horizon; peak output over initial spending is a different number. Repair: the one-step estimate with its own interval.
- *A summed response* needs a standard error that includes the covariances across horizons. The square root of the summed squared errors treats the horizons as independent. With a persistent outcome this is usually too small, because the horizons share shocks and overlapping outcomes, and valid errors at each horizon do not repair it. For an outcome in growth rates it can be about right or too large, so do not assume the direction. Repair: regress the summed outcome on the shock in one step, or estimate the horizons as a system.
- *A claim about several horizons together* is usually not supported by bands computed horizon by horizon. Repair: a joint (sup-t) band or test, or a statement about one horizon. A claim of one sign over a range set in advance, such as all reported horizons, needs neither if every confidence interval there is on that side of zero.

## Do not overclaim

- Do not require both a VAR and local projections, or a fixed number of lags.
- Do not present a change of estimator as a fix for a weak identifying assumption.
- Do not reject linear responses because the economy is not linear. On an observed shock or valid instrument they still estimate a weighted average of effects.
- Do not treat wide local-projection bands as a flaw in the paper. They may be the honest statement of what the sample can show.
- Dismiss the concern if the appendix reports the alternative interval, predictability test, or information check and the conclusion holds.

## Verified canonical sources

All verified 2026-12-24 unless a later date is given. Links lead to the version read.

- José Luis Montiel Olea, Mikkel Plagborg-Møller, Eric Qian, and Christian Wolf (2025), “Local Projections or VARs? A Primer for Macroeconomists,” prepared for the *NBER Macroeconomics Annual*. [arXiv](https://arxiv.org/pdf/2503.17144). The same authors (2026), “Double Robustness of Local Projections and Some Unpleasant VARithmetic,” *Econometrica* 94(4): 1313–1343. [arXiv version](https://arxiv.org/pdf/2405.09509). Support LP-01, LP-02, LP-04, and LP-05.
- Mikkel Plagborg-Møller and Christian Wolf (2021), “Local Projections and VARs Estimate the Same Impulse Responses,” *Econometrica* 89(2): 955–980. [Author version](https://par.nsf.gov/servlets/purl/10281002). Supports LP-02 and LP-03.
- Eric Leeper, Todd Walker, and Shu-Chun Susan Yang (2008), “Fiscal Foresight: Analytics and Econometrics.” [Working paper](https://caepr.indiana.edu/RePEc/inu/caeprp/caepr2008-013.pdf). Supports LP-03. Later version: *Econometrica*, 2013.
- José Luis Montiel Olea and Mikkel Plagborg-Møller (2021), “Local Projection Inference Is Simpler and More Robust Than You Think,” *Econometrica* 89(4): 1789–1823. [arXiv version](https://arxiv.org/pdf/2007.13888). Supports LP-05.
- Michael Bauer and Eric Swanson (2023), “A Reassessment of Monetary Policy Surprises and High-Frequency Identification,” *NBER Macroeconomics Annual* 37: 87–155. [Author version](https://www.michaeldbauer.com/files/MPS.pdf). Supports LP-01. Verified 2026-12-25.
- Michal Kolesár and Mikkel Plagborg-Møller (2025), “Dynamic Causal Effects in a Nonlinear World: The Good, the Bad, and the Ugly,” *Journal of Business & Economic Statistics* 43(4): 737–754. [arXiv version](https://arxiv.org/pdf/2411.10415). Supports LP-02 and the note on linear responses.
- Edward Herbst and Benjamin Johannsen (2024), “Bias in Local Projections,” *Journal of Econometrics* 240(1): 105655. [Working paper](https://www.federalreserve.gov/econres/feds/files/2020010pap.pdf). Supports LP-05.
- Sílvia Gonçalves, Ana María Herrera, Lutz Kilian, and Elena Pesavento (2024), “State-Dependent Local Projections,” *Journal of Econometrics* 244(2): 105702. [Working paper](https://www.dallasfed.org/~/media/documents/research/papers/2023/wp2302.pdf). Supports LP-06.
- Mario Alloza (2022), “Is Fiscal Policy More Effective During Recessions?” *International Economic Review* 63(3): 1271–1292. [2016 working paper](https://www.lse.ac.uk/CFM/assets/pdf/CFM-Discussion-Papers-2016/CFMDP2016-31-Paper.pdf). Supports the comparison of averages in LP-06 (Section 2). Verified 2026-12-25.
- James Hamilton (2018), “Why You Should Never Use the Hodrick-Prescott Filter,” *Review of Economics and Statistics* 100(5): 831–843. [Author version](https://econweb.ucsd.edu/~jhamilto/hp.pdf). Supports LP-06. He also faults the one-sided version, so do not present it as the only repair. Verified 2026-12-25.
- Christian Wolf (2020), “SVAR (Mis)identification and the Real Effects of Monetary Policy Shocks,” *American Economic Journal: Macroeconomics* 12(4): 1–32. [Working paper](https://economics.mit.edu/sites/default/files/publications/mp_id_201910.pdf). Renée Fry and Adrian Pagan (2011), “Sign Restrictions in Structural Vector Autoregressions: A Critical Review,” *Journal of Economic Literature* 49(4): 938–960. [Working paper](https://crawford.anu.edu.au/sites/default/files/2026-05/22_Fry_Pagan_2010.pdf). Support LP-07. Verified 2026-12-25.
- Atsushi Inoue and Lutz Kilian (2026), “The Conventional Impulse Response Prior in VAR Models with Sign Restrictions,” *Journal of Applied Econometrics* 41(3): 310–322. [Working paper](https://www.dallasfed.org/~/media/documents/research/papers/2025/wp2516.pdf). Supports LP-07 and describes the opposing view of Baumeister and Hamilton (2015). Bands without a prior: Granziera, Moon, and Schorfheide (2018), *Quantitative Economics* 9(3): 1087–1121. [arXiv](https://arxiv.org/pdf/1709.10196). Verified 2026-12-25.
- Òscar Jordà and Alan Taylor (2025), “Local Projections,” *Journal of Economic Literature* 63(1): 59–110. [Working paper](https://www.frbsf.org/wp-content/uploads/wp2024-24.pdf). Supports LP-08 and the panel note in LP-05.
