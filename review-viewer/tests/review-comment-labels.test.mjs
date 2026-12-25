import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import test from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { reviewCommentNumbers, withCommentJumpLinks } from "../lib/review-comment-labels.ts";

function finding(id, importance_rank, severity, report_channel, extra = {}) {
  return { id, importance_rank, severity, report_channel, status: "open", evidence: [], ...extra };
}

// Stored in an order that matches neither the ranks nor the report.
const shuffled = [
  finding("WRITE-02", 6, "minor", "writing"),
  finding("MINOR-01", 5, "minor", "substance"),
  finding("LOGIC-02", 2, "critical", undefined, { decision_role: "posture_material" }),
  finding("WRITE-01", 3, "major", "writing"),
  finding("GONE-01", 1, "critical", "substance", { status: "resolved" }),
  finding("LOGIC-01", 4, "critical", "substance", { decision_role: "potentially_dispositive" }),
  finding("DESIGN_A-01", 4, "major", "substance"),
];

function labels(findings) {
  return Object.fromEntries(Array.from(reviewCommentNumbers(findings), ([id, value]) => [id, value.label]));
}

test("comments carry the report's numbers when the ledger is stored out of order", () => {
  const expected = {
    "LOGIC-01": "Comment 1",
    "LOGIC-02": "Comment 2",
    "DESIGN_A-01": "Comment 3",
    "MINOR-01": "Comment 4",
    "WRITE-01": "Editing comment 1",
    "WRITE-02": "Editing comment 2",
  };
  assert.deepEqual(labels(shuffled), expected);
  assert.deepEqual(labels([...shuffled].reverse()), expected);
});

test("comment numbers agree with the generated revision plan", () => {
  const scripts = fileURLToPath(new URL("../../econ-review/scripts", import.meta.url));
  const program = [
    "import json, sys",
    "sys.path.insert(0, sys.argv[1])",
    "import generate_fix_plan as plan",
    "rows = [row for row in json.load(sys.stdin) if row['status'] not in {'dismissed', 'resolved'}]",
    "print(json.dumps(plan.comment_labels(rows)))",
  ].join("\n");
  const result = spawnSync(process.platform === "win32" ? "python" : "python3", ["-B", "-c", program, scripts], {
    input: JSON.stringify(shuffled),
    encoding: "utf8",
  });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(labels(shuffled), JSON.parse(result.stdout));
});

test("the marker after the other-major-issues list becomes one working button per comment", () => {
  const report = [
    "## Other major issues",
    "",
    "- **First title:** Why it matters.",
    "- **Second title:** Why that matters.",
    "",
    "<!-- linked_finding_ids: DESIGN_A-01, WRITE-01, GONE-01 -->",
    "",
    "## Is the argument convincing?",
  ].join("\n");
  const html = renderToStaticMarkup(React.createElement(
    ReactMarkdown,
    { remarkPlugins: [remarkGfm], skipHtml: true },
    withCommentJumpLinks(report, reviewCommentNumbers(shuffled)),
  ));
  assert.match(html, /<\/ul>\s*<p><a href="#finding=DESIGN_A-01">Go to comment 3 →<\/a> <a href="#finding=WRITE-01">Go to editing comment 1 →<\/a><\/p>\s*<h2>/);
  assert.doesNotMatch(html, /GONE-01|linked_finding_ids/);
});

test("single markers and the older visible line keep their buttons", () => {
  const numbers = reviewCommentNumbers(shuffled);
  assert.equal(withCommentJumpLinks("<!-- finding_id: DESIGN_A-01 -->", numbers), "[Go to comment 3 →](#finding=DESIGN_A-01)");
  assert.equal(
    withCommentJumpLinks("Linked findings: `LOGIC-01`, `MINOR-01`. Read both.", numbers),
    "[Go to comment 1 →](#finding=LOGIC-01) [Go to comment 4 →](#finding=MINOR-01)\n\n*Read both.*",
  );
  assert.equal(withCommentJumpLinks("<!-- finding_id: GONE-01 -->", numbers), "<!-- finding_id: GONE-01 -->");
});
