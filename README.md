# Econ Paper Review Skill

**Get a tough, fair referee report on your economics paper — before a real referee sees it.**

An add-on (agent skill) for Claude Code and Codex. [Install it](#install) by pasting one prompt into either, then ask for a review.

[![License: PolyForm Noncommercial](https://img.shields.io/badge/License-PolyForm%20Noncommercial-blue.svg)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-ready-8A2BE2.svg)](#install)
[![Codex](https://img.shields.io/badge/Codex-ready-brightgreen.svg)](#install)
[![en](https://img.shields.io/badge/lang-English-red.svg)](./README.md)
[![中文](https://img.shields.io/badge/语言-中文-yellow.svg)](./README.zh-CN.md)

*Source-available and free for academic, personal, and other noncommercial research use — see [License](#license).*

| The referee report | The detailed comments |
|---|---|
| ![First page of a sample AI referee report on an economics paper: overall assessment and main strengths](docs/images/sample-referee-report.png) | ![A detailed-comments page: each issue quotes the manuscript, explains the concern, and ends in concrete suggestions](docs/images/sample-detailed-comments.png) |

*Two pages from the bundled [39-comment sample review (PDF)](docs/sample-review/paper-review.pdf). Version 0.4.0 wrote it in full mode for a leading field journal, on a [demonstration manuscript](docs/sample-review/demo-paper.pdf) with an invented country, invented data and intentional errors. Four separate AI checkers then compared the review with the manuscript and the studies it cites. They led to about 60 corrections, from wrong details about cited studies to claims stated too strongly, and the published version includes them. Before you act on a review of your own paper, check the review's quotations, numbers, and statements about cited studies.*

`econ-review` reads your paper the way a careful journal referee would: first it works out what you are claiming and how your evidence supports it, then it checks everything it can verify — identification, tables, proofs, numbers, references, writing — and gives you a referee report plus a step-by-step plan for fixing what it found. It never rewrites your paper. That part stays yours.

*Built for economics. Also works well for finance, accounting, political economy, and other social science papers that rest on data, causal inference, or formal models.*

## What you get

A finished review lands in a clean `review/` folder next to your paper. If that folder is synced (an Overleaf project in Dropbox, iCloud Drive, OneDrive, Box) or tracked by git, the agent asks first, because the review is confidential. The folder holds:

- **`paper-review.pdf`** — the primary report: a professionally typeset, bookmarked PDF with the referee report, every detailed comment, editing comments, and the revision plan.
- **`reports/`** — the same reports as Markdown. The revision plan is a prioritized to-do list written to be handed straight to your agents.
- **`README.md`** — a one-page summary that tells you what to read first.
- **`supporting/`** — working files for the Review Desk and later review rounds. Its `README.md` sums up what the review could not check; most authors never need the other files.

Every comment quotes the relevant manuscript text — or, when the issue comes from a checked comparison or calculation, states that basis directly — then explains why it matters and what to do:

> ### 8. Section 4.2, p. 5: Table 1 reports a mean above the maximum for employment, the denominator of productivity
>
> **Issue**: Table 1 gives a mean of 23.40 employees and a maximum of 19.00, which no sample can satisfy.
>
> **Relevant text**: Table 1, employees: mean 23.40, standard deviation 7.31, minimum 3.00, maximum 19.00.
>
> **Concern**: Employment is the denominator of the outcome, value added per worker, so an error in the variable itself, and not only in the table, would reach every estimate in the paper. The sample rule admits firms with 3 to 49 employees in 2008, so a maximum of 19 would be surprising in itself. Figure 4 adds a third picture: if panel (a) shows mean employment, all three sectors stand near 12, and no average of them can be 23.40. Section 4.2 repeats the mean in the text (“The average firm has 23 employees”), so this is probably not a slip in one table cell. The data file behind Table 1 decides which number is wrong; the paper alone cannot.
>
> **Suggestions**: Recompute the employment row from the estimation file, correct whichever entry is wrong, and confirm that the regressions use the same employment variable. A wrong maximum needs one correction in the table; a wrong mean also changes the text and the description of the sample. If the employment variable itself is at fault, compute productivity again and re-estimate every table. State what panel (a) of Figure 4 measures and reconcile it with Table 1.

*(Comment 8 of the bundled sample review, verbatim. Full reviews keep every issue that survives verification — up to 100 substantive comments and 30 editing comments.)*

**[Read the full sample review (PDF)](docs/sample-review/paper-review.pdf)** — all 39 comments, not just the excerpt above.

## Install

Works on macOS, Windows, and Linux. The recommended installation is a
standalone skill, which keeps the short `/econ-review` command in Claude Code
and `$econ-review` mention in Codex. Paste this into either client:

```text
Install or update Econ Review as a standalone skill for this client. Clone
https://github.com/hanlulong/econ-paper-review-skill to a temporary folder, read
INSTALL.md in that copy from start to finish, and follow its agent installation
contract. Do not work from a summary of the web page. Handle installation,
same-client migration, and verification yourself; keep exactly one active copy
for this client, do not change the other client, and do not ask me to run
commands. Report completion or the one genuine blocker.
```

Use the same prompt later to update Econ Review; the workflow is idempotent and
reuses a compatible runtime. Updating also repairs a standalone copy installed
before v0.3.0, which carried plugin manifests and therefore appeared as
`econ-review@skills-dir` in Claude Code and `econ-review:econ-review` in Codex.

Installing needs `git` (on a Mac without it, run `xcode-select --install`),
about 100 MB of disk space, network access, and an existing Python 3.10+ with
working `venv` and pip bootstrapping support. Setup writes outside your project,
so an agent that works in a sandbox, as Codex does, asks before it runs setup;
approve that request, or setup cannot finish. On macOS the built-in `python3` is
3.9; before pasting the prompt, install Python 3.13 or 3.14 from
[python.org](https://www.python.org/downloads/macos/) (3.15 also works), or run
`brew install python@3.12` or `uv python install 3.12`.

To review a PDF you also need [Poppler](https://poppler.freedesktop.org/) on
`PATH`. The prompt does not install it: run `brew install poppler` (Homebrew) or
`conda install -c conda-forge poppler` (Conda, any system), or ask your agent to
install it. A scanned paper also needs
[Tesseract](https://tesseract-ocr.github.io/) and its data for the paper's
language. TeX, Pandoc, Node.js, and administrator access are not required.

<details>
<summary>Direct standalone installation from a checkout</summary>

```bash
git clone https://github.com/hanlulong/econ-paper-review-skill.git
cd econ-paper-review-skill
python3 scripts/install_econ_review.py --dry-run --global --all --with-review-desk
python3 scripts/install_econ_review.py --global --all --with-review-desk
```

On macOS, if `python3 --version` still reports 3.9 after you install a newer
Python, run these commands with the versioned interpreter, for example
`python3.12` instead of `python3`.

Use `--claude` or `--codex` instead of `--all` when installing for only one
client. On native Windows, run
`python scripts\install_econ_review.py --global --all --with-review-desk` in
PowerShell. Use the machine's working Python 3.10+
command; the optional `py` launcher is not required. If a compatible, working
LuaLaTeX or Tectonic renderer is available, the report uses it; otherwise it
uses the maintained built-in PDF renderer. Review Desk is prebuilt and needs no
Node.js or npm. See [INSTALL.md](INSTALL.md) for migration, updates, source
installation, project-local setup, and what to do if `~/.claude` is a symbolic
link or the package download fails.

</details>

<details>
<summary>Optional native plugin installation</summary>

Native plugins remain available for users who prefer marketplace-managed
updates. Do not install both the standalone skill and native plugin in the same
client. Plugin skills are namespaced: use `/econ-review:econ-review` in Claude
Code or `$econ-review:econ-review` in Codex.

Claude Code:

```text
/plugin marketplace add OpenEconAI/plugins
/plugin install econ-review@openeconai
```

Codex:

```bash
codex plugin marketplace add OpenEconAI/plugins
codex plugin add econ-review@openeconai
```

Plugin clients do not provide a portable trusted post-install action. After a
direct plugin install, start a new session and send the agent this one message:

```text
Run econ-review-setup now and finish its user-level setup with Review Desk.
```

The plugin already contains the complete review workflow and setup tool. The
setup message may download only the declared core Python packages into Econ
Review's private environment; it never uploads a manuscript or silently
installs system software. After each plugin update, send the same message in a
new session so Review Desk is updated too. See [the installation guide](INSTALL.md)
for migration, removal, and troubleshooting.

Never paste a token or package-index credential into chat or a shell command.

</details>

## Use it

The skill can activate automatically from an ordinary paper-review request.
Put your manuscript in your working directory — the PDF, plus the LaTeX or
Markdown source if you have it — and send one request, for example one of these:

```text
Review this paper in full mode for a leading field journal.
Review this paper in quick mode and identify the three largest submission risks.
Reconstruct the theory and empirical design before giving detailed comments.
```

To invoke the standalone skill explicitly, use `/econ-review` in Claude Code
or `$econ-review` in Codex.

Papers in Chinese, Japanese, or Korean work too: the report is in English and
quotes the paper in its own language. Papers in Arabic or Hebrew are not
supported.

`quick` gives you the biggest risks fast. `full`, the default, goes through every section, table, figure, equation, footnote, and appendix. Name a target journal or tier if you want a recommendation such as "reject" or "revise and resubmit". When it finishes, open `review/paper-review.pdf`; `review/README.md` gives the file map, how to open the review in Review Desk, and the next-round steps.

> [!IMPORTANT]
> **A full review often takes 30 minutes or longer**, and a long or technical paper with live literature verification may take substantially longer. Let it run to the end — the verification passes that keep the comments trustworthy happen late in the run. If it stops early, ask your agent to continue the unfinished review; it resumes at the first unfinished stage. Use `quick` mode when you need a faster first pass over the largest risks.
>
> **Stay nearby at the start of a full review.** The agent may first ask whether you are an author and where to put the review. It then shows you how it understood your question, design, and main result, and waits for you to confirm or correct it before it writes any criticism. This is your chance to fix a misreading early. Your client may also ask you to approve commands and file writes along the way, depending on its permission settings.
>
> **To leave it running,** answer those questions in your request and add "run unattended; do not stop for confirmation". The review then records that you did not confirm its reading of the paper. Choose a permission mode that does not stop for approvals as well: in Claude Code, [auto mode](https://code.claude.com/docs/en/permission-modes) is meant for long tasks, while accept-edits mode covers file edits but not every command.

Then hand the to-do list to your agent. P0 items are essential before submission, P1 items are the other substantive revisions, and P2 items are copyediting and polish.

```text
Implement the P0 items in review/reports/revision-plan.md. Follow each instruction,
never invent results or citations, and report what changed where.
```

You decide, your agent revises, and the next review round checks every change. The [Review Desk](#the-review-desk-optional) is optional for a single review, but the next round needs the decisions you export from it; `review/README.md` lists the steps.

## Why you can trust the comments

AI peer review usually fails in one of two ways: it makes things up, or it hands you a generic checklist. This skill was built specifically against both:

- **It reads your paper before it judges it.** It reconstructs the argument first and, where the supplied inputs permit, re-derives key equations and traces reported results. Comments come from understanding the paper, not from pattern-matching on keywords.
- **It checks comments against the source.** Quotations, equations, tables, and figures are checked against the supplied source or rendered PDF pages; reviewer-derived comparisons and calculations are labeled in plain language instead of presented as quotations.
- **It argues with itself before it argues with you.** Before a major comment reaches the report, the skill searches your paper and appendix for the strongest reply you could make. If your reply would win, the comment is deleted.
- **It checks your contribution against live literature.** In full mode, each important novelty and citation claim becomes a targeted search, unless you do not allow searches or a search would reveal your paper; candidate papers are screened, authors and versions confirmed, and available full texts read before the review calls a citation missing or a contribution overstated. When the evidence is not decisive, it says so. For an unpublished paper, the searches leave out the title, authors, and distinctive phrases unless you allow them.

Every review also passes a set of automatic consistency checks before it is shown to you as finished.

## What it covers

Any kind of economics paper: empirical, experimental, descriptive, prediction and machine learning, structural, theoretical, macro, and mixed. The review adapts to how your paper actually works — its identification, inference, logic and proofs, magnitudes, framing of the contribution, terminology, exhibits, references, and reproducibility.

Seven designs have their own set of checks, used only when your paper relies on them: difference-in-differences, instrumental variables, regression discontinuity, randomized and survey experiments, shift-share and examiner (judge) instruments, synthetic control, and local projections and VARs. Each set also says what a referee should not demand.

**Not just economics.** The checks target how a paper's evidence supports its claims — research design, causal inference, estimation and inference, formal models and proofs, tables and figures, reproducibility — so papers in finance, accounting, management, political science, public policy, and other empirical social sciences get the same depth of review. Journal norms and literature search are economics-first for now, and the search covers work in English best; anything field-specific the review can't assess is said plainly rather than guessed.

## What it does not do

It won't write your paper, estimate your acceptance odds, or invent citations. When it couldn't check something — a dataset it didn't have, a figure it couldn't read — it says so instead of pretending; `review/supporting/README.md` sums this up. And it doesn't claim to beat human referees: treat it as a tough extra reader before submission, not a replacement for peer review. It also won't guess whether a paper was written with AI: it reviews the paper, not how it was produced.

Refereeing a submission for a journal? Check the journal's reviewer AI policy first. Many journals bar uploading a submission to AI tools or require you to disclose AI use, and the skill asks before it reviews a manuscript you did not write.

## How it compares to Refine.ink and other AI review services

[Refine](https://www.refine.ink/) deserves credit for showing economists that AI pre-submission review is worth taking seriously. The two tools do the same job with different trade-offs, and some authors will want both:

| | econ-review (this skill) | Refine.ink |
|---|---|---|
| **Cost** | Free for noncommercial use; source-available — you bring your own Claude Code or Codex subscription | First document free, then $49.99 per review ($30–40 each in packs, as of December 2026) |
| **Iteration** | Built for rounds: review → decide each comment in Review Desk → your agents revise → the next round rechecks every decision | Checks a revised draft against the earlier review, comment by comment (beta); each review uses a paid credit (single, pack, or monthly subscription from $40 for one review) |
| **Deliverable** | Referee report + verified detailed comments + editing comments + a revision plan written for your agents | Overall feedback + detailed comments on reasoning, numbers, evidence, and writing, tied to passages and tagged by severity and fix effort + a chat to question them + an API |
| **Where your paper goes** | Your own agent sends it to your AI provider under your existing terms; nothing is uploaded to us | Uploaded to their service (ISO 27001 certified, SOC 2 Type 2 attested; Refine says it does not train on papers) |
| **Openness** | Every prompt, check, and rubric is in this repo — read it, fork it, tune it to your field | Closed pipeline |
| **Setup** | Requires Claude Code or Codex | None — upload a PDF |

In August 2026 Refine [announced](https://www.refine.ink/blog/economics-journal-partnerships) that the American Economic Association and the Econometric Society use it in their publication processes, mainly to check a paper's technical execution and exposition before publication.

Stanford's [PaperReview.ai](https://paperreview.ai/), another hosted reviewer, is free and analyzes the first 15 pages of a paper.

If you cannot use Claude Code or Codex, a hosted service is the practical choice today — or wait for the [hosted version](#roadmap) of this skill. This page makes no comparative quality claims: the bundled benchmark cases check that the right audits run, not how many real errors a review finds.

## The Review Desk (optional)

A local web viewer that turns a long review into a decided, trackable revision plan:

![Review workflow: your paper becomes a referee report, you decide each comment in Review Desk, your agents revise from the to-do list, and the next round rechecks every decision](docs/images/review-desk-flow.png)

1. **Read the report first.** The Desk opens on the referee report, and every concern links straight to its detailed comment.
2. **Decide each comment.** Read it beside its manuscript evidence, add your instruction or disagreement, set your own P0/P1/P2 priority, and make one clear decision — keep it **Open**, mark it **Ready for review** after a change or reasoned response, or **Set aside**.
3. **Hand off the plan.** The Desk assembles your decisions into a prioritized to-do list and a structured response template for your agents.
4. **Close the loop.** Mark every comment as read and decided. When your plan says **Ready to hand off**, click **Download decisions** and **Advanced task file**, and save both files in `review/`. The next review round checks every decision and runs a fresh full-paper sweep for new problems.

![Review Desk walkthrough: read the referee report, jump to a comment, decide it, and hand off the revision plan](docs/images/review-desk.gif)

Everything stays on your machine — no uploads or accounts.

The recommended installation includes a verified, prebuilt copy. To open it, ask your agent to "open this review in Review Desk", or run the launch command that setup printed; the address is `http://127.0.0.1:48127/`. Launching it again reuses the verified local server; `--port PORT` selects another loopback port. Your decisions are saved in the browser for that address, so export them before switching browsers or ports. To try the Desk before your first review finishes, choose **Open review folder** and select `docs/sample-review/review` from a copy of this repository (ask your agent to clone it, or use **Code → Download ZIP** on GitHub): a small example with two comments, not the 39-comment sample above. Node.js is required only to modify or rebuild the viewer; see [review-viewer/README.md](review-viewer/README.md).

## Roadmap

- A blind benchmark, with errors embedded rather than described and a sealed answer key, before any precision, recall, or comparative claims
- More design-specific checks (structural estimation, calibrated macro models)
- Round-by-round usability improvements for author, implementation-agent, and re-review handoffs
- **A hosted version** — upload a PDF and receive the full review without a command line. Coming later.

## Related projects

- [econ-writing-skill](https://github.com/hanlulong/econ-writing-skill) — the writing-side sibling: this skill judges the paper, that one helps you write it
- [econ-slides-skill](https://github.com/hanlulong/econ-slides-skill) — after the revision: turn the paper into a professional Beamer talk with a speaker script
- [stata-mcp](https://github.com/hanlulong/stata-mcp) — run Stata from AI agents
- [awesome-ai-for-economists](https://github.com/hanlulong/awesome-ai-for-economists) — the broader toolbox

## Development and advanced installation

PDF backends, the output contract, the validation suite, and the release process are documented in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## License

Econ Paper Review is source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE). It is free to use, modify, and share for personal research, study, and other noncommercial purposes under that license. PolyForm expressly permits use by charitable organizations, educational institutions, public research organizations, public safety or health organizations, environmental protection organizations, and government institutions, regardless of their funding source or related funding obligations.

Use outside those permissions, including commercial use by other organizations, requires separate terms. For commercial licensing, contact [hanlulong@gmail.com](mailto:hanlulong@gmail.com). The copyright holder may also offer the software under other terms and reserves the right to operate paid hosted services, including a future premium service.

Unless a file or third-party notice says otherwise, the public license covers the repository's first-party source code, documentation, prompts, schemas, tests, designs, and bundled first-party materials. Third-party components remain under their respective licenses; see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

Contributions are welcome, and contributors retain ownership of their work. Before proposing a code or documentation change, read [`CONTRIBUTING.md`](CONTRIBUTING.md).

---

If this catches something a referee would have caught, star the repo so other economists find it — and if it gets something wrong or misses something, open an issue. Bad comments are bugs here, not opinions.
