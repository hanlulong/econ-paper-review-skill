# Cross-family review benchmark

This benchmark is designed to test whether `econ-review` routes checks from claims and evidentiary objects rather than from a single paper label. It is a framework regression harness, not a completed evaluation or a claim that the skill outperforms another product.

The six synthetic rubric cases cover empirical causal, descriptive/measurement, structural/quantitative, macro/dynamic, formal theory, and mixed theory-empirical work. Each case contains:

- a short original manuscript with seeded, independently checkable issues;
- expected active conceptual burden parents, plus exact facets only where the distinction is part of the test;
- expected issues, each with alternative text patterns that locate comments worth reading; and
- clean traps that should not become findings.

The rubric for every case is in `cases.json`.

The clean traps matter as much as the seeded issues. For example, the descriptive case must not be criticized for lacking causal identification when it makes no causal claim, and the individually randomized experiment must not receive a ritual cluster-robustness comment without a dependence trigger.

The seeded issues also test connective review work that can be missed by method-name checklists: whether a claimed endpoint follows from the paper's economic objects, whether a direct or alternative channel bypasses the preferred explanation, whether promised or collected objects are supported in the results, whether results that are interpreted jointly are coherent, and whether quantitative magnitudes and transport claims have an appropriate benchmark. Applicability is part of the test: a scoped descriptive signal should not receive a fabricated population-overreach criticism, and a qualitative theory result should not receive a ritual effect-size or statistical-power demand.

Most manuscripts state their own seeded problems, so covering them shows judgment more than discovery. The randomized case has one error that its manuscript does not disclose: the reported p-value of 0.04 cannot come from the reported numbers. A 9-point gap around a pooled rate of 82 percent gives a two-sided p-value of about 0.10 or higher, even with all 181 respondents and before trimming removes some of them.

## Rubrics versus executed packages

`cases.json` and `papers/` contain rubric-only seeds. They are not reviews and do not count as executed evidence. A completed end-to-end run exists only when a full review package has been generated under `reviews/<case-id>/`; generated packages are intentionally excluded from the distributed repository.

The evaluator reports `rubric_case_count`, `executed_package_count`, and `missing_review_packages` separately. Do not report benchmark recall, false-positive performance, or cross-family completion from rubric files alone.

## Run an evaluation

Review a case's manuscript in full mode and place the finished `review/` folder at `benchmarks/reviews/<case-id>/`. The evaluator reads the canonical files from its `supporting/` subfolder; a folder that holds those files directly also works. Then run:

```bash
python3 benchmarks/evaluate.py
```

The default available-only mode checks parent-level burden routing, selected paper-specific facets, and the atomic finalizer's `--check` for review packages that exist. A draft or receipt-less directory never counts as executed benchmark evidence, even when its intermediate JSON happens to validate. Parent states aggregate through each row's stable `parent_id`: active takes precedence over a not-applicable sibling, while an absent parent remains unassessed. Missing packages are reported as `not_run` and do not fail this exploratory command. A present but unreadable or unfinalized package does fail.

Use strict mode before a release or any end-to-end claim:

```bash
python3 benchmarks/evaluate.py --require-all
```

Strict mode fails if any rubric lacks `reviews/<case-id>/`, as well as when an executed package is invalid or misses its expected burdens. The distributed package intentionally contains no generated reviews, so strict mode is expected to fail on a clean checkout until all six packages have been produced. A strict pass shows that finished packages exist and that the expected audits ran, not that the seeded problems were found. The evaluator reports each dimension separately and never collapses them into an unsupported quality or superiority score.

### Keyword mentions are not detections

`keyword_mentions` lists the comments whose own words match a rubric pattern, under `expected_issues` for the seeded problems and `unwanted_issues` for the clean traps. It never affects the exit code and is not a recall or false-positive rate. The patterns see words, not meaning: a comment that praises the mechanism matches a pattern for a weak mechanism, a comment that rejects clustered standard errors matches the clustering trap, and a sound comment in other words may match nothing. Use the list to find comments, then read them against the manuscript to decide what the review caught. Only the reviewer's own diagnosis fields are searched, one finding at a time, so words split across comments or quoted from the manuscript do not match.

Each evaluated case also reports `active_substance_count`, the number of open or challenged referee-report findings, and `active_writing_count`, the number of open or challenged editing comments. A package with many findings matches more patterns through volume alone.

The benchmark manuscripts and rubrics are public-safe synthetic fixtures. Real manuscripts, competitor reports, and private evaluation labels do not belong here.
