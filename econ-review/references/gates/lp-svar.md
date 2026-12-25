# Local Projections, VAR, and Structural VAR Lens

Load this lens only when a headline claim is an impulse response, a multiplier, or a historical decomposition estimated from time-series or panel data by local projections, a vector autoregression, or a structural VAR. Use the macro and empirical branches first. Responses computed from a calibrated or estimated equilibrium model belong to the structural branch.

## Scope

Separate two questions. Identification asks why the shock is a shock. Estimation asks how its effects are traced out. Local projections and VARs differ only on the second. A paper that reports forecasts alone does not need this lens.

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

**Trigger:** an observed or constructed shock, or an instrument for one. The regression uses whatever is left of the shock after the controls. Ask whether earlier public information predicts it, and whether other news arrived at the same time. High-frequency monetary policy surprises, for example, have been found to be correlated with data published before the announcement. Look for a regression of the shock on earlier data and for the dates of the largest shocks. Repairs: that regression, the response to the unpredicted part, or controls for the predictors. Say which result is at stake: in that example, removing the predictable part left the effects on asset prices largely unchanged and made the estimated effects on the economy larger.

### LP-02 — The identifying assumption is defended as economics

**Trigger:** a causal reading of the responses. With enough lags, local projections and VARs estimate the same responses, so moving from one to the other does not weaken the assumption behind the shock. For timing restrictions, ask which variables cannot react within the period and whether that is believable at the paper's frequency. If the shock is identified from changes in volatility or from non-normal errors, note that this leans on the model being linear; when it is not, the estimate can be nonzero with no true effect. Repairs: an argument for the restriction, a plausible alternative restriction, or predictive wording.

### LP-03 — The VAR contains enough information to recover the shock

**Trigger:** a structural VAR, a proxy VAR that uses an outside instrument for VAR residuals, or local projections that get the shock from a timing restriction. All three assume that the shock can be recovered from current and past values of the included variables. This can fail when people learn of a policy, such as a tax change, before it appears in the data. If the paper has an outside instrument, local projections with it, or a VAR with it ordered first, do not need this for relative responses. Look for forward-looking variables or a discussion of news. Repairs: one of those two alternatives where an instrument exists, or added variables that carry the news. Do not raise this for a local projection on an observed shock.

### LP-04 — VAR intervals at longer horizons

**Trigger:** the headline rests on the interval, not only the point estimate, from a VAR with few lags. Small errors in the lag structure can make such intervals too narrow, mostly at horizons beyond the lag length, and standard lag tests may not detect it. Accept either a local-projection interval at the same horizons or a VAR with enough lags that its interval is about as wide. This is a recent recommendation from one group of authors and practice has not settled. The same authors find that VARs with few lags often give more accurate point estimates, so do not criticize the point estimates on this ground.

### LP-05 — Local projections in short, persistent samples

**Trigger:** few time periods, persistent variables, or long horizons. Look for lags of the outcome and the shock among the controls. With these included, heteroskedasticity-robust errors usually do as well as or better than autocorrelation-corrected (HAC) ones. HAC errors already reported are not an error. That advice is for a single time series. In a panel, choose the level from [inference-audit.md](../inference-audit.md), and remember that a shock common to all units leaves them dependent within a period. In short samples the responses are biased, toward zero when they share one sign across horizons, and adding more countries or firms need not help. Repairs: a bias correction, or less weight on the longest horizons.

### LP-06 — Responses that depend on the state of the economy

**Trigger:** different effects claimed for recessions, high debt, or the lower bound on interest rates. If the state is itself moved by macroeconomic shocks, state-dependent local projections recover the response to a very small shock, not to a large one. Look for how the state is dated and how large the shocks discussed are. Look also for an interval on the difference between states, not only on each state. Repairs: limit the claim to small shocks, use a state set by outside events, or use a model in which the state can change.

### LP-07 — Sign and narrative restrictions

**Trigger:** restrictions that allow a range of responses. Many responses fit the data equally well, so the reported band mixes sampling uncertainty with the prior over that range. How serious this is remains debated. Some authors warn that the usual prior is informative by accident. Others show that it need not be, and that it matters little when the range is narrow. Look for the source of each restriction, the width of the range, and the prior that is implied for the responses. Ask for that prior only when the range is wide and the conclusion depends on it.

### LP-08 — Units, multipliers, and bands

**Trigger:** a magnitude, a multiplier, or a statement about the whole path. A cumulative multiplier divides the summed response of output by the summed response of spending over the same horizon; peak output over initial spending is a different number. Check the shock size, the units, and whether bands are 68 or 95 percent. Bands computed horizon by horizon do not support a claim about several horizons together. Repairs: the one-step estimate of the multiplier with its own interval, a joint (sup-t) band or test, or a statement about one horizon.

## Do not overclaim

- Do not require both a VAR and local projections, or a fixed number of lags.
- Do not present a change of estimator as a fix for a weak identifying assumption.
- Do not reject linear responses because the economy is not linear. On an observed shock or valid instrument they still estimate a weighted average of effects.
- Do not treat wide local-projection bands as a flaw in the paper. They may be the honest statement of what the sample can show.
- Dismiss the concern if the appendix reports the alternative interval, predictability test, or information check and the conclusion holds.

## Verified canonical sources

All verified 2026-12-24 unless a later date is given. Where a working-paper version was read, the link leads to it.

- José Luis Montiel Olea, Mikkel Plagborg-Møller, Eric Qian, and Christian Wolf (2025), “Local Projections or VARs? A Primer for Macroeconomists,” prepared for the *NBER Macroeconomics Annual*. [arXiv](https://arxiv.org/pdf/2503.17144). The same authors (2026), “Double Robustness of Local Projections and Some Unpleasant VARithmetic,” *Econometrica* 94(4): 1313–1343. [arXiv version](https://arxiv.org/pdf/2405.09509). Support LP-01, LP-02, LP-04, and LP-05.
- Mikkel Plagborg-Møller and Christian Wolf (2021), “Local Projections and VARs Estimate the Same Impulse Responses,” *Econometrica* 89(2): 955–980. [Author version](https://par.nsf.gov/servlets/purl/10281002). Supports LP-02 and LP-03.
- Eric Leeper, Todd Walker, and Shu-Chun Susan Yang (2008), “Fiscal Foresight: Analytics and Econometrics.” [Working paper](https://caepr.indiana.edu/RePEc/inu/caeprp/caepr2008-013.pdf). Supports the role of early news in LP-03. A later version appeared in *Econometrica* in 2013.
- José Luis Montiel Olea and Mikkel Plagborg-Møller (2021), “Local Projection Inference Is Simpler and More Robust Than You Think,” *Econometrica* 89(4): 1789–1823. [arXiv version](https://arxiv.org/pdf/2007.13888). Supports LP-05.
- Michael Bauer and Eric Swanson (2023), “A Reassessment of Monetary Policy Surprises and High-Frequency Identification,” *NBER Macroeconomics Annual* 37: 87–155. [Author version](https://www.michaeldbauer.com/files/MPS.pdf). Supports LP-01. Verified 2026-12-25.
- Michal Kolesár and Mikkel Plagborg-Møller (2025), “Dynamic Causal Effects in a Nonlinear World: The Good, the Bad, and the Ugly,” *Journal of Business & Economic Statistics* 43(4): 737–754. [arXiv version](https://arxiv.org/pdf/2411.10415). Supports LP-02 and the note on linear responses.
- Edward Herbst and Benjamin Johannsen (2024), “Bias in Local Projections,” *Journal of Econometrics* 240(1): 105655. [Working paper](https://www.federalreserve.gov/econres/feds/files/2020010pap.pdf). Supports LP-05.
- Sílvia Gonçalves, Ana María Herrera, Lutz Kilian, and Elena Pesavento (2024), “State-Dependent Local Projections,” *Journal of Econometrics* 244(2): 105702. [Working paper](https://www.dallasfed.org/~/media/documents/research/papers/2023/wp2302.pdf). Supports LP-06.
- Atsushi Inoue and Lutz Kilian (2026), “The Conventional Impulse Response Prior in VAR Models with Sign Restrictions,” *Journal of Applied Econometrics* 41(3): 310–322. [Working paper](https://www.dallasfed.org/~/media/documents/research/papers/2025/wp2516.pdf). Supports LP-07 and describes the opposing view of Baumeister and Hamilton (2015).
- Òscar Jordà and Alan Taylor (2025), “Local Projections,” *Journal of Economic Literature* 63(1): 59–110. [Working paper](https://www.frbsf.org/wp-content/uploads/wp2024-24.pdf). Supports LP-08 and the panel note in LP-05.
