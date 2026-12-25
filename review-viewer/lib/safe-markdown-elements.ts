import { createElement, type ReactNode } from "react";
import { safeExternalReviewDocumentHref } from "./review-documents.ts";

/**
 * Links in review text never replace the app, because that would close the
 * open review. Web links open in a new tab; anything else is plain text.
 */
export function SafeMarkdownLink({ href, children }: { href?: string; children?: ReactNode }) {
  const external = safeExternalReviewDocumentHref(href);
  return external
    ? createElement(
      "a",
      { href: external, target: "_blank", rel: "noopener noreferrer" },
      children,
      createElement("span", { className: "visually-hidden" }, " (opens in a new tab)"),
    )
    : createElement(
      "span",
      { className: "blocked-report-link", title: "This link does not lead to a review document or a web page" },
      children,
    );
}

/** Review text cannot load pictures; say that one was left out. */
export function OmittedMarkdownImage({ alt }: { alt?: string }) {
  return createElement("span", { className: "blocked-report-image" }, `[Image omitted from report view${alt ? `: ${alt}` : ""}]`);
}
