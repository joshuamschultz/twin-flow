// Screenshots at the mockup sizes, for a by-eye check against mockups/*.png.
// Run: npx playwright test tests/browser/process/shoot.spec.ts
import { test } from "@playwright/test";
import { example, openOffline, openServed, portfolio, results } from "./fill";

for (const width of [1280, 820]) {
  for (const scheme of ["light", "dark"] as const) {
    test(`process page ${width} ${scheme}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.emulateMedia({ colorScheme: scheme });
      await openOffline(page, results(), `shot-${width}-${scheme}.html`);
      await page.waitForTimeout(300);
      await page.screenshot({
        path: `test-results/process/shots/process-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
    test(`portfolio page ${width} ${scheme}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.emulateMedia({ colorScheme: scheme });
      await openOffline(page, portfolio(), `pf-shot-${width}-${scheme}.html`);
      await page.waitForTimeout(300);
      await page.screenshot({
        path: `test-results/process/shots/portfolio-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
  }
}

for (const width of [1280, 820]) {
  test(`live builder ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await openServed(page, results(), {
      meta: example("example.live-meta.json"),
      run: () => ({
        status: 200,
        body: (example("example.live-run.json") as { response: unknown })
          .response,
      }),
    });
    await page.getByRole("button", { name: "Try your own mix" }).click();
    await page.getByRole("button", { name: "Run" }).click();
    await page.getByTestId("run-result").waitFor();
    await page
      .getByLabel("Who does: Make the label")
      .selectOption("order_agent");
    await page.screenshot({
      path: `test-results/process/shots/live-${width}.png`,
    });
  });
}
