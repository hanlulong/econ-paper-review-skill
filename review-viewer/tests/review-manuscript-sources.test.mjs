import assert from "node:assert/strict";
import test from "node:test";

import {
  AMBIGUOUS_MANUSCRIPT_NOTICE,
  selectManuscriptPath,
  selectManuscriptTexts,
  UNDECLARED_SOURCE_ID,
} from "../lib/local-review-package.ts";
import { exactAnchorExcerpt, loadManuscriptTexts, prepareManuscriptText } from "../lib/review-manuscript-context.ts";
import { sha256Hex } from "../lib/review-fingerprint.ts";

function pdfSource(id, role) {
  return {
    id,
    role,
    media_type: "application/pdf",
    path: `evidence/pdf-ingestion/${id}/source/${role}.pdf`,
    extraction: { path: `evidence/pdf-ingestion/${id}/manuscript.md` },
  };
}

/** Offsets as the review package records them: characters, not UTF-16 units. */
function anchor(id, sourceId, text, passage) {
  const start = Array.from(text.slice(0, text.indexOf(passage))).length;
  return { id, source_id: sourceId, start_char: start, end_char: start + Array.from(passage).length, content_sha256: sha256Hex(passage) };
}

test("a paper and an appendix load side by side and are checked against their own text", async () => {
  const sources = [pdfSource("SRC-01", "manuscript"), pdfSource("SRC-02", "appendix")];
  const root = "paper/review/supporting";
  const files = {
    [`${root}/findings.json`]: "{}",
    [`${root}/run.json`]: "{}",
    [`${root}/evidence/pdf-ingestion/SRC-01/manuscript.md`]: "The paper text. Main estimate.",
    [`${root}/evidence/pdf-ingestion/SRC-02/manuscript.md`]: "Appendix proof of Lemma A.1.",
  };
  const selection = selectManuscriptTexts({ paths: Object.keys(files), reviewRoot: root, sources });
  assert.equal(selection.notice, "");
  assert.equal(selection.primaryId, "SRC-01");
  assert.equal(selection.paths.get("SRC-01"), `${root}/evidence/pdf-ingestion/SRC-01/manuscript.md`);
  assert.equal(selection.paths.get("SRC-02"), `${root}/evidence/pdf-ingestion/SRC-02/manuscript.md`);

  const loaded = await loadManuscriptTexts(selection, async (path) => files[path]);
  const inAppendix = anchor("ANC-02", "SRC-02", files[selection.paths.get("SRC-02")], "Lemma A.1");
  assert.equal(exactAnchorExcerpt(loaded.bySource["SRC-02"], inAppendix, sha256Hex).highlight, "Lemma A.1");
  assert.equal(exactAnchorExcerpt(loaded.bySource["SRC-01"], inAppendix, sha256Hex).exact, false);
});

test("the copy inside the package wins when the paper also sits beside the review", () => {
  const paths = ["paper/rct.md", "paper/review/supporting/findings.json", "paper/review/supporting/sources/rct.md"];
  const source = { id: "SRC-01", role: "manuscript", path: "sources/rct.md", media_type: "text/markdown", extraction: null };
  const selection = selectManuscriptTexts({ paths, reviewRoot: "paper/review/supporting", sources: [source] });
  assert.deepEqual([...selection.paths], [["SRC-01", "paper/review/supporting/sources/rct.md"]]);
  assert.equal(selection.notice, "");
  // The same rule holds for older packages that name sources only in run.json.
  assert.equal(
    selectManuscriptPath({ paths, reviewRoot: "paper/review/supporting", sourcePaths: ["sources/rct.md"] }),
    "paper/review/supporting/sources/rct.md",
  );
});

test("an unclear manuscript leaves the review readable without context", () => {
  const older = selectManuscriptTexts({
    paths: ["findings.json", "run.json", "one/paper.md", "two/paper.md"],
    reviewRoot: "",
    undeclaredSourcePaths: ["paper.md"],
  });
  assert.deepEqual([older.paths.size, older.primaryId, older.notice], [0, null, AMBIGUOUS_MANUSCRIPT_NOTICE]);

  // Two declared texts share a name and only one loose file was picked, so it could be either.
  const loose = selectManuscriptTexts({
    paths: ["findings.json", "run.json", "source-manifest.json", "manuscript.md"],
    reviewRoot: "",
    sources: [pdfSource("SRC-01", "manuscript"), pdfSource("SRC-02", "appendix")],
  });
  assert.deepEqual([loose.paths.size, loose.primaryId, loose.notice], [0, null, AMBIGUOUS_MANUSCRIPT_NOTICE]);
});

test("loose files, TeX sources, and undeclared single manuscripts are still matched", () => {
  const paths = ["findings.json", "run.json", "source-manifest.json", "paper.tex"];
  const tex = { id: "SRC-01", role: "manuscript", path: "sources/paper.tex", media_type: "text/x-tex" };
  assert.equal(selectManuscriptTexts({ paths, reviewRoot: "", sources: [tex] }).paths.get("SRC-01"), "paper.tex");
  assert.equal(
    selectManuscriptTexts({ paths: ["findings.json", "run.json", "draft.md"], reviewRoot: "" }).paths.get(UNDECLARED_SOURCE_ID),
    "draft.md",
  );
  const appendixOnly = selectManuscriptTexts({
    paths: ["r/findings.json", "r/evidence/pdf-ingestion/SRC-02/manuscript.md"],
    reviewRoot: "r",
    sources: [pdfSource("SRC-01", "manuscript"), pdfSource("SRC-02", "appendix")],
  });
  assert.equal(appendixOnly.primaryId, null, "an appendix must never stand in for the paper");
});

test("one unreadable text does not take the others with it", async () => {
  const selection = { paths: new Map([["SRC-01", "r/paper.md"], ["SRC-02", "r/appendix.md"]]), primaryId: "SRC-01", notice: "" };
  const loaded = await loadManuscriptTexts(selection, async (path) => {
    if (path === "r/paper.md") throw new Error("not valid UTF-8");
    return "Appendix text.";
  });
  assert.deepEqual(Object.keys(loaded.bySource), ["SRC-02"]);
  assert.equal(loaded.primaryId, null);
  assert.match(loaded.notice, /paper\.md could not be read/);
});

test("passages after a mathematical italic beta still match", () => {
  const text = "Let \u{1D6FD} and \u{1D6FE} be given. The estimate is 0.42. The rest follows \u{1D6FD}.";
  const passage = anchor("ANC-01", "SRC-01", text, "The estimate is 0.42.");
  const prepared = prepareManuscriptText(text);
  assert.deepEqual(prepared.astral.slice(0, 2), [4, 10]);
  for (const source of [text, prepared]) {
    const excerpt = exactAnchorExcerpt(source, passage, sha256Hex);
    assert.equal(excerpt.exact, true);
    assert.equal(excerpt.highlight, "The estimate is 0.42.");
  }
  const whole = { id: "ANC-02", start_char: 0, end_char: Array.from(text).length, content_sha256: sha256Hex(text) };
  assert.equal(exactAnchorExcerpt(prepared, whole, sha256Hex).highlight, text);
  assert.equal(exactAnchorExcerpt(prepared, { ...whole, end_char: whole.end_char + 1 }, sha256Hex).exact, false);
  // Context edges never fall between the two halves of one character.
  const edge = exactAnchorExcerpt(prepared, passage, sha256Hex, passage.start_char - 5, 19);
  assert.equal(edge.before.isWellFormed() && edge.after.isWellFormed(), true);
});
