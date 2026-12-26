import react from "@vitejs/plugin-react";
import { existsSync } from "node:fs";
import type { IncomingMessage } from "node:http";
import { resolve } from "node:path";
import { fileURLToPath, URL } from "node:url";
import { defineConfig, type Connect, type Plugin } from "vite";

// Development and preview of the app. The shipped bundle has its own settings
// in vite.static.config.ts; both build the same page in static/.
const inViewer = (path: string) => fileURLToPath(new URL(path, import.meta.url));

// The headers that scripts/launch_review_desk.py sends for the installed app.
const securityHeaders = {
  "Content-Security-Policy": "default-src 'self'; base-uri 'self'; connect-src 'self'; font-src 'self' data:; form-action 'self'; frame-ancestors 'none'; img-src 'self' data: blob:; object-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'",
  "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "Cross-Origin-Opener-Policy": "same-origin",
};

// Browsers mark requests that come from another web page. Such a page may link
// to the app, but not load anything else from it.
function isRefused({ headers, url }: IncomingMessage): boolean {
  const site = headers["sec-fetch-site"] ?? "none";
  return site !== "same-origin" && site !== "none" && url?.split("?")[0] !== "/";
}

// A plugin, because Vite's own header settings leave out its error responses.
function protectReviews(): Plugin {
  const protect = (headers: Record<string, string>): Connect.NextHandleFunction => (request, response, next) => {
    for (const [name, value] of Object.entries(headers)) response.setHeader(name, value);
    if (!isRefused(request)) return next();
    response.statusCode = 403;
    response.end();
  };
  return {
    name: "review-desk-protect-reviews",
    configureServer(server) {
      server.middlewares.use(protect({
        ...securityHeaders,
        // React's development refresh adds one inline script, and Vite waits for
        // a restarted server in a worker made from a blob.
        "Content-Security-Policy": `${securityHeaders["Content-Security-Policy"].replace("script-src 'self'", "script-src 'self' 'unsafe-inline'")}; worker-src 'self' blob:`,
      }));
    },
    configurePreviewServer(server) {
      // Vite does not notice this when npm starts it, and serves empty pages.
      if (!existsSync(resolve(server.config.root, server.config.build.outDir, "index.html"))) {
        throw new Error("Nothing is built yet. Run npm run build first.");
      }
      server.middlewares.use(protect(securityHeaders));
    },
  };
}

// Browser storage belongs to one address, so another port would hide the
// decisions saved in earlier development sessions. Stop if 3000 is taken.
const local = { port: 3000, strictPort: true, cors: false };

// macOS Seatbelt blocks FSEvents, so Codex previews need polling for HMR.
const isCodexSeatbeltSandbox = process.env.CODEX_SANDBOX === "seatbelt";

export default defineConfig({
  // A missing review file must answer 404. The default "spa" would answer with
  // the page itself, which the loader would then read as a damaged review.
  appType: "mpa",
  // Keep what the cleanup before it printed.
  clearScreen: false,
  root: inViewer("./static"),
  publicDir: inViewer("./public"),
  plugins: [react(), protectReviews()],
  server: {
    ...local,
    // Only what the page is built from. A test run can leave a private review
    // beside these folders.
    fs: { allow: ["./static", "./app", "./lib", "./node_modules"].map(inViewer) },
    watch: isCodexSeatbeltSandbox ? { useFsEvents: false, usePolling: true } : undefined,
  },
  preview: local,
  build: {
    emptyOutDir: true,
    outDir: inViewer("./dist"),
  },
});
