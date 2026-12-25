import type { Finding } from "./review-ledger-contract.ts";
import { sortReviewFindings } from "./review-view-state.ts";

type NumberedFinding = Pick<
  Finding,
  "id" | "status" | "severity" | "decision_role" | "importance_rank" | "report_channel" | "evidence" | "paper_position"
>;

export type ReviewCommentNumber = {
  channel: "substance" | "writing";
  number: number;
  /** "Comment 3" or "Editing comment 1", exactly as the generated reports print it. */
  label: string;
};

const numbersByLedger = new WeakMap<readonly NumberedFinding[], ReadonlyMap<string, ReviewCommentNumber>>();

/**
 * Number comments the way the generated reports do, whatever order the ledger
 * is stored in. The referee report and the editing report each count from 1, in
 * the order of severity, decision role, importance rank, and finding ID.
 */
export function reviewCommentNumbers(findings: readonly NumberedFinding[]): ReadonlyMap<string, ReviewCommentNumber> {
  const known = numbersByLedger.get(findings);
  if (known) return known;
  const active = findings
    .filter((finding) => !["dismissed", "resolved"].includes(finding.status))
    .sort((left, right) => (left.id < right.id ? -1 : left.id > right.id ? 1 : 0));
  const counts = { substance: 0, writing: 0 };
  const numbers = new Map<string, ReviewCommentNumber>();
  for (const finding of sortReviewFindings(active, "importance")) {
    const channel = finding.report_channel === "writing" ? "writing" : "substance";
    const number = (counts[channel] += 1);
    numbers.set(finding.id, {
      channel,
      number,
      label: `${channel === "writing" ? "Editing comment" : "Comment"} ${number}`,
    });
  }
  numbersByLedger.set(findings, numbers);
  return numbers;
}

/** Turn the report generator's hidden finding markers into links Review Desk renders as buttons. */
export function withCommentJumpLinks(markdown: string, numbers: ReadonlyMap<string, ReviewCommentNumber>): string {
  const jumpLinks = (ids: string[]) => ids
    .flatMap((id) => {
      const target = numbers.get(id);
      return target ? [`[Go to ${target.label.toLowerCase()} →](#finding=${id})`] : [];
    })
    .join(" ");
  return markdown.split("\n").map((line) => {
    // Current generator format: machine-readable markers in HTML comments. One
    // marker follows each principal concern and the "Other major issues" list.
    const marker = line.match(/^<!--\s*(?:linked_finding_ids|finding_id):\s*([^>]*?)\s*-->\s*$/);
    if (marker) return jumpLinks(marker[1].split(/[,\s]+/).filter(Boolean)) || line;
    // Older format: a visible "Linked findings: `ID`, `ID`." line.
    if (!line.startsWith("Linked findings:")) return line;
    const body = line.slice("Linked findings:".length);
    const idList = body.match(/^\s*(?:`[^`]+`[,\s]*)+\.?/)?.[0] || "";
    const links = jumpLinks(Array.from(idList.matchAll(/`([^`]+)`/g), (token) => token[1]));
    if (!links) return line;
    const remainder = body.slice(idList.length).trim();
    return remainder ? `${links}\n\n*${remainder}*` : links;
  }).join("\n");
}
