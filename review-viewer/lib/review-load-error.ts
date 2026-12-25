import { MultipleReviewPackagesError, UnsafePackagePathError } from "./local-review-package.ts";

/** Explain a failed load in plain words and keep the exact reason beside it. */
export function reviewLoadError(error: unknown): { message: string; detail: string } {
  const detail = error instanceof Error ? error.message : typeof error === "string" ? error : "";
  return { message: loadMessage(error, detail.toLowerCase()), detail };
}

function loadMessage(error: unknown, reason: string): string {
  if (error instanceof MultipleReviewPackagesError) {
    return `This folder holds more than one finished review: ${error.folders.join(", ")}. Open the one you want directly.`;
  }
  if (error instanceof UnsafePackagePathError) {
    return `The review folder contains a file whose name cannot be opened safely: “${error.path}”. Remove or rename it if you added it, then open the folder again.`;
  }
  if (error instanceof Error && ["NotReadableError", "NotFoundError"].includes(error.name)) {
    return "A file in the review folder could not be read. If the folder is kept in cloud storage, make it available offline, then open it again.";
  }
  if (/schema|contract|unsupported.*version|version.*unsupported/.test(reason)) {
    return "This review was created by an unsupported older or newer version. Update Review Desk or regenerate the review, then try again.";
  }
  if (/sha-?256|hash|finaliz|receipt|artifact|integrity|gate|different review id|ids do not match/.test(reason)) {
    return "Some files changed after the review was generated. Reopen the untouched finished review folder or regenerate the review.";
  }
  if (/size|too many|more than|processing limit/.test(reason)) {
    return "This folder is too large to open safely. Choose the finished review folder itself, without unrelated files.";
  }
  return "This is not a complete review folder. Open the finished review folder that contains the report and its supporting files.";
}
