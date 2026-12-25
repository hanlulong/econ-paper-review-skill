import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";

// Development and preview of the app. The shipped bundle has its own settings
// in vite.static.config.ts; both build the same page in static/.
const viewerRoot = fileURLToPath(new URL(".", import.meta.url));
const inViewer = (path: string) => fileURLToPath(new URL(path, import.meta.url));

// The headers that scripts/launch_review_desk.py sends for the installed app.
const securityHeaders = {
  "Content-Security-Policy": "default-src 'self'; base-uri 'self'; connect-src 'self'; font-src 'self' data:; form-action 'self'; frame-ancestors 'none'; img-src 'self' data: blob:; object-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'",
  "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "Cross-Origin-Opener-Policy": "same-origin",
};

// Browser storage belongs to one address, so a new port would hide the
// decisions saved in earlier development sessions.
const port = 3000;

// macOS Seatbelt blocks FSEvents, so Codex previews need polling for HMR.
const isCodexSeatbeltSandbox = process.env.CODEX_SANDBOX === "seatbelt";

export default defineConfig({
  // A missing review file must answer 404. The default "spa" would answer with
  // the page itself, which the loader would then read as a damaged review.
  appType: "mpa",
  root: inViewer("./static"),
  publicDir: inViewer("./public"),
  plugins: [react()],
  server: {
    port,
    headers: {
      ...securityHeaders,
      // React's development refresh adds one inline script.
      "Content-Security-Policy": securityHeaders["Content-Security-Policy"].replace("script-src 'self'", "script-src 'self' 'unsafe-inline'"),
    },
    fs: { allow: [viewerRoot] },
    watch: isCodexSeatbeltSandbox ? { useFsEvents: false, usePolling: true } : undefined,
  },
  preview: { port, headers: securityHeaders },
  build: {
    emptyOutDir: true,
    outDir: inViewer("./dist"),
  },
});
