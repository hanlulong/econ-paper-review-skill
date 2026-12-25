# Revision Plan

<!-- review-navigation:start -->
> **Review files:** [Start here](README.md) · [Referee report](report.md) · [Editing comments](editing-comments.md) · [Revision plan](fix-plan.md)
<!-- review-navigation:end -->

Objective: improve the paper for the intended audience by resolving the verified concerns below.

## How to use this plan

Work through P0, then P2, in the order listed. Within a priority level, prerequisites come first and the rest follow the report's order of importance. A later review confirms whether each revision resolves the concern by comparing it with the **Done when** condition.

Items keep the numbers they have in the referee report (**Comment N**) and the editing comments (**Editing comment N**), so each number names the same issue in every document. The plan gives the main repair and the test for when it is done; the comment gives the evidence, the reasons, and every step. A **Replace** line gives wording for the present text; use it only if it is still right once the action is done. A **Narrower claim** line says what the paper could claim instead.

## P0 — essential before submission

### Comment 1: The global uniqueness claim fails at the equality boundary
<!-- finding_id: LOGIC-01 -->

- **Severity:** critical
- **Where:** Section 2 boundary case; Section 3 proposition
- [ ] **Action:** Add a tie-breaking rule or state a set-valued equilibrium at the boundary. See Comment 1 for the rest.
- **Replace:** “unique for every parameter value” with “unique away from the boundary; at equality both actions are optimal”
- **Narrower claim:** Limit the proposition to parameter values away from the equality boundary.
- **Payoff:** Preempts a direct logical objection to the headline proposition.
- **Done when:** Proposition 1 and its proof either supply a tie-breaking rule or state set-valued equilibrium at equality, and the comparative-static summary uses the same boundary qualification.
- **Effort:** hours

## P2 — copyediting and optional polish

### Editing comment 1: The proposition summary has a subject-verb agreement error
<!-- finding_id: WRT-01 -->

- **Severity:** minor
- **Where:** Section 3 proposition summary
- [ ] **Action:** Replace “characterize” with “characterizes.”
- **Payoff:** Removes an objective grammar error from the proposition summary.
- **Done when:** The proposition summary uses 'characterizes' with the singular subject and no duplicate occurrence remains.
- **Effort:** hours
