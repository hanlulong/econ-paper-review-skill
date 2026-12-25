# Example review packages

Two complete packages for an invented one-page theory note. Each shows the files a reviewer writes by hand, in the state just before `scripts/finalize_review.py` runs. The files that the finalizer writes are left out on purpose.

- `quick/`: a quick review with one major comment, no literature search, and no recomputation.
- `full/`: a full review with one major comment and one copyedit. The note is split into two coverage units, and every ledger row names the units it covers. `evidence/candidates.json` also keeps one candidate that was refuted; an early pass raised it, so `second_sweep.rejected_candidate_count` in `evidence/coverage.json` stays 0. The major comment carries every kind of evidence: a quotation, a comparison of two passages, a computation, something missing from the paper, and an earlier paper. `evidence/external-sources.json` records a finished literature search with two invented sources, one read in full and one known only from its abstract.
- `exhibit-rows.json`: one row for `figures.json` and one for `tables.json`, because the note has neither.
- `round-reconciliation.json`: the reviewer's decisions in a second round of `full/`. The author put the copyedit off and set the major comment aside. Start your own with `scripts/round_reconciliation.py --start`, which fills in the hashes and the rows.

How to use them:

1. Before writing a file, open the file with the same name here, in the folder of the mode you are running. Do not read the whole folder.
2. Copy the structure and replace every value. Nothing here describes your paper: the findings, IDs, hashes, dates, and the words in the notes all belong to the example.
3. Keep only the rows your paper supports. A real paper usually needs more claims, terms, coverage units, and findings than this note, and different `dimensions` may apply to it.

The rules that connect one file to another are in `references/output-contracts.md`, under "Rules that join the files".
