import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const css = await readFile(new URL("../app/globals.css", import.meta.url), "utf8");

function declarations(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = new RegExp(`${escaped}\\s*\\{([^}]+)\\}`).exec(css);
  assert.ok(match, `missing CSS rule for ${selector}`);
  return match[1];
}

test("evidence-sheet content keeps its intrinsic height and scrolls with the sheet", () => {
  assert.match(declarations(".evidence-sheet > *"), /flex-shrink:\s*0/);
});

test("ordinary evidence notes remain visible while deliberate collapsed notes clip", () => {
  const ordinary = declarations(".evidence-note");
  assert.match(ordinary, /overflow:\s*visible/);
  assert.doesNotMatch(ordinary, /overflow:\s*hidden/);

  const collapsed = declarations(".evidence-note.evidence-collapsed");
  assert.match(collapsed, /max-height:\s*320px/);
  assert.match(collapsed, /overflow:\s*hidden/);
});

test("every style variable is defined in the stylesheet that ships", () => {
  // An undefined variable without a fallback cancels its whole declaration.
  const active = css.replace(/\/\*[\s\S]*?\*\//g, "");
  const names = (text, pattern) => [...new Set([...text.matchAll(pattern)].map((match) => match[1]))];
  const definedOn = (selector) => names([...active.matchAll(/^([^\s{}][^{}]*?)\s*\{([^}]*)\}/gm)]
    .filter((rule) => rule[1] === selector).map((rule) => rule[2]).join(";"), /(--[\w-]+)\s*:/g);
  const everywhere = definedOn(":root");
  const used = names(active, /var\(\s*(--[\w-]+)\s*\)/g);
  assert.ok(used.includes("--font-sans") && used.includes("--font-mono"));
  // The workspace sets this one itself, and holds every pane that uses it.
  assert.deepEqual(used.filter((name) => !everywhere.includes(name)), ["--author-action-dock-height"]);
  assert.ok(definedOn(".workspace-grid").includes("--author-action-dock-height"));
});
