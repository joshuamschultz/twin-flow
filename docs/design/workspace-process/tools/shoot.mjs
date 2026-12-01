// Screenshot the eight workspace mockups at 1280 and 820, light and dark (TF-007 T-309, T-303).
// Run from the repo root:  node docs/design/workspace-process/tools/shoot.mjs
// Needs Playwright: set PW to a node_modules folder that has it (default web/node_modules).
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const mock = path.join(here, "..", "mockups");
const pw = process.env.PW || path.join(here, "..", "..", "..", "..", "web", "node_modules");
const { chromium } = createRequire(path.join(pw, "x.js"))("playwright");

const only = process.argv[2];
const browser = await chromium.launch();
for (const name of ["projects", "run-panel", "history", "compare", "forecast", "setup-editor", "setup-file", "portfolio"]) {
  if (only && only !== name) continue;
  for (const width of [1280, 820]) {
    for (const theme of ["light", "dark"]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
      await page.goto(pathToFileURL(path.join(mock, name + ".html")).href + "?theme=" + theme);
      await page.screenshot({ path: path.join(mock, `${name}-${width}-${theme}.png`), fullPage: true });
      const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      console.log(name, width, theme, errors.length ? "ERRORS " + errors.join(" | ") : "ok", over > 0 ? "OVERFLOW-X " + over : "");
      await page.close();
    }
  }
}
await browser.close();
