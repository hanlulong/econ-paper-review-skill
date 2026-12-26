import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { access, cp, mkdir, mkdtemp, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

test("review bundle sync requires explicit publication authorization", async () => {
  const registryUrl = new URL("../public/reviews/index.json", import.meta.url);
  const before = await readFile(registryUrl, "utf8");
  const environment = { ...process.env };
  delete environment.ALLOW_PUBLISH;

  const result = spawnSync(process.execPath, ["--experimental-strip-types", "scripts/sync-review.mjs"], {
    cwd: new URL("..", import.meta.url),
    env: environment,
    encoding: "utf8",
  });

  assert.notEqual(result.status, 0);
  assert.match(`${result.stdout}${result.stderr}`, /ALLOW_PUBLISH=1/);
  assert.match(`${result.stdout}${result.stderr}`, /confidential reviews/i);
  assert.equal(await readFile(registryUrl, "utf8"), before, "a refused sync must not delete or rewrite existing assets");
});

test("sync and tests stop while another run's review copies exist", async () => {
  const root = await realpath(await mkdtemp(join(tmpdir(), "review-desk-sync-")));
  try {
    for (const folder of ["scripts", "lib"]) {
      await cp(fileURLToPath(new URL(`../${folder}`, import.meta.url)), join(root, "review-viewer", folder), { recursive: true });
    }
    for (const name of [".review-test-backup-a", "public/.review-test-backup-a", "public/.reviews-stage-1-2", "public/.reviews-backup-1-2"]) {
      const copy = join(root, "review-viewer", name);
      await mkdir(join(copy, "reviews"), { recursive: true });
      for (const command of [["scripts/sync-review.mjs", "--allow-publish"], ["scripts/test-viewer.mjs"]]) {
        const result = spawnSync(process.execPath, ["--experimental-strip-types", ...command], {
          cwd: join(root, "review-viewer"),
          encoding: "utf8",
        });
        assert.equal(result.status, 1);
        assert.match(result.stderr, /^Stopped: another test or sync/m);
        assert.ok(result.stderr.includes(copy), result.stderr);
        await access(join(copy, "reviews"));
      }
      await rm(copy, { recursive: true });
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("generated review assets are ignored at both repository scopes", async () => {
  const [rootIgnore, viewerIgnore] = await Promise.all([
    readFile(new URL("../../.gitignore", import.meta.url), "utf8"),
    readFile(new URL("../.gitignore", import.meta.url), "utf8"),
  ]);

  assert.match(rootIgnore, /^\/review-viewer\/public\/reviews\/$/m);
  assert.match(viewerIgnore, /^\/public\/reviews\/$/m);
  // The working copies of an interrupted sync or test run.
  for (const pattern of ["/public/.review*/", "/.review-test-backup-*/"]) {
    assert.ok(rootIgnore.split("\n").includes(`/review-viewer${pattern}`));
    assert.ok(viewerIgnore.split("\n").includes(pattern));
  }
});

test("viewer npm scripts use native-Windows-compatible environment handling", async () => {
  const packageJson = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
  for (const name of ["dev", "dev:bundled", "build", "build:bundled", "start"]) {
    assert.doesNotMatch(packageJson.scripts[name], /(?:^|&&\s*)[A-Z_][A-Z0-9_]*=/);
  }
  assert.match(packageJson.scripts["dev:bundled"], /--allow-publish/);
  assert.match(packageJson.scripts["build:bundled"], /--allow-publish/);
  const harness = await readFile(new URL("../scripts/test-viewer.mjs", import.meta.url), "utf8");
  assert.match(harness, /process\.env\.npm_execpath/);
  assert.match(harness, /process\.env\.ComSpec \|\| "cmd\.exe"/);
  assert.match(harness, /process\.execPath/);
});

test("authorized sync stages and validates before replacing published assets", async () => {
  const source = await readFile(new URL("../scripts/sync-review.mjs", import.meta.url), "utf8");
  assert.match(source, /prepareBundle/);
  assert.match(source, /verifyStagedBundle/);
  assert.match(source, /exhibitPaths/);
  assert.match(source, /source-manifest\.json/);
  assert.match(source, /computations\.json/);
  assert.match(source, /analytical-audit\.json/);
  assert.match(source, /claims\.json/);
  assert.match(source, /finalization\.json/);
  assert.match(source, /validateReviewPackageWithPython/);
  assert.match(source, /verifyReviewFinalization/);
  assert.match(source, /Object\.keys\(receipt\.artifacts\)\.map/);
  assert.match(source, /validateReviewComputationLinks/);
  assert.match(source, /Missing or unsafe exhibit render/);
  assert.match(source, /copyDeclaredDocument\(bundle\.reviewRoot, destination, relativePath\)/);
  assert.match(source, /rename\(stageRoot, publicRoot\)/);
  assert.doesNotMatch(source, /rm\(publicRoot/);
  assert.ok(source.indexOf("const prepared = await Promise.all") < source.indexOf("rename(publicRoot, backupRoot)"));
  assert.ok(source.indexOf("validateReviewPackageWithPython") < source.indexOf("rename(publicRoot, backupRoot)"));
});

test("test preservation and cleanup cannot leave a copied backup bundle in the build", async () => {
  const [preserver, harness] = await Promise.all([
    readFile(new URL("../scripts/preserve-review-bundle.mjs", import.meta.url), "utf8"),
    readFile(new URL("../scripts/test-viewer.mjs", import.meta.url), "utf8"),
  ]);
  assert.match(preserver, /mkdtemp\(resolve\(dirname\(parent\), "\.review-test-backup-"\)\)/);
  assert.match(harness, /finally\s*\{/);
  assert.match(harness, /"scripts\/clear-review-bundles\.mjs", "--in-test"/);
});

test("cleanup removes every copied review but keeps one that a test run set aside", async () => {
  const root = await mkdtemp(join(tmpdir(), "review-desk-cleanup-"));
  try {
    const script = join(root, "scripts/clear-review-bundles.mjs");
    await mkdir(dirname(script), { recursive: true });
    await cp(fileURLToPath(new URL("../scripts/clear-review-bundles.mjs", import.meta.url)), script);
    const run = (...options) => {
      const result = spawnSync(process.execPath, [script, ...options], { encoding: "utf8" });
      assert.equal(result.status, 0, result.stderr);
      return result.stderr;
    };
    run(); // Nothing has been built yet.

    const copied = ["reviews/paper", "sample-review", ".reviews-stage-1-2/paper", ".reviews-backup-1-2/paper"];
    const reviews = [
      ...copied.map((name) => `public/${name}/findings.json`),
      ...["dist", "dist/client"].flatMap((folder) => [...copied, ".review-test-backup-a/reviews"].map((name) => `${folder}/${name}/findings.json`)),
    ];
    const setAside = ["public/.review-test-backup-a/reviews/findings.json", ".review-test-backup-b/reviews/findings.json"];
    const kept = ["public/favicon.svg", "dist/index.html", "dist/client/index.html"];
    for (const path of [...reviews, ...setAside, ...kept]) {
      await mkdir(dirname(join(root, path)), { recursive: true });
      await writeFile(join(root, path), "x");
    }
    await mkdir(join(root, ".review-test-backup-empty"));
    assert.equal(run("--in-test"), "", "a test run must not report its own backup");
    const report = run();
    for (const name of [".review-test-backup-a", ".review-test-backup-b"]) {
      assert.ok(report.includes(`${join(root, name)}. If no test is running now`), report);
      await access(join(root, name, "reviews/findings.json"));
    }
    assert.doesNotMatch(report, /backup-empty/);
    await assert.rejects(access(join(root, "public/.review-test-backup-a")), { code: "ENOENT" }, "a build would copy it");
    for (const path of reviews) await assert.rejects(access(join(root, path)), { code: "ENOENT" }, `${path} must be removed`);
    for (const path of kept) await access(join(root, path));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
