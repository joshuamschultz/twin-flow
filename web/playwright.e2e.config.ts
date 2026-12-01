import { defineConfig } from "@playwright/test";
import { rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

// W15 (TF-007 T-310): the workspace process flow end to end, against the REAL service with
// the fake process port (tests/fakes/process_port.py). Own ports and own workspace folder,
// so it runs beside the main suite. Run: npx playwright test -c playwright.e2e.config.ts
const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "..");
const API_PORT = Number(process.env.TWINFLOW_E2E_API_PORT ?? 8791);
const WEB_PORT = Number(process.env.TWINFLOW_E2E_WEB_PORT ?? 5291);
// Workers load this file again: only the first load clears the folder; the env carries it.
if (!process.env.TWINFLOW_E2E_ROOT) {
  process.env.TWINFLOW_E2E_ROOT = resolve(
    here,
    "test-results",
    ".workspace-e2e",
  );
  rmSync(process.env.TWINFLOW_E2E_ROOT, { recursive: true, force: true });
}
const ROOT = process.env.TWINFLOW_E2E_ROOT;
process.env.TWINFLOW_WEB = `http://127.0.0.1:${WEB_PORT}`;
const env = {
  ...process.env,
  VIRTUAL_ENV: "",
  TWINFLOW_API_TARGET: `http://127.0.0.1:${API_PORT}`,
  PYTHONPATH: repo,
  TWINFLOW_PROCESS_PORT: "tests.fakes.process_port:FakeProcessPort",
  TWINFLOW_FAKE_SECONDS_PER_RUN: "0.02",
} as Record<string, string>;

export default defineConfig({
  testDir: "./tests/browser/workspace-process",
  testMatch: "e2e.spec.ts",
  outputDir: "test-results/e2e",
  timeout: 180000,
  workers: 1,
  use: {
    browserName: "chromium",
    headless: true,
    viewport: { width: 1440, height: 1000 },
    launchOptions: {
      executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
    },
  },
  webServer: [
    {
      command: `uv run twinflow serve --port ${API_PORT} --workspace-root "${ROOT}"`,
      cwd: repo,
      env,
      url: `http://127.0.0.1:${API_PORT}/openapi.json`,
      reuseExistingServer: false,
      timeout: 120000,
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort --host 127.0.0.1`,
      cwd: here,
      env,
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 60000,
    },
  ],
});
