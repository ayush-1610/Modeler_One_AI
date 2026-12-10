// The frame around every page: a keyboard reaches the page past the sidebar in one step, the sidebar says where you
// are, and an address with no page says so instead of Next's default screen and leads to the projects. With no project
// yet, Home says so in one sentence and starts the work (UX-23, C32) instead of showing a row of zeros.
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

test("the skip link, the current page in the sidebar, and an address with no page", async ({ page }) => {
  await page.goto("/");
  // the page itself, not its loading state (the skeleton has nothing to tab to)
  await expect(page.getByTestId("dash-new-project")).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to the page" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.locator("#content")).toBeFocused();
  await page.keyboard.press("Tab");
  // the next stop is on the page, not in the sidebar
  expect(await page.evaluate(() => !!document.activeElement?.closest(".content"))).toBe(true);

  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  await page.goto("/projects/start");
  await expect(nav.getByRole("link", { name: "Start from proposal" })).toHaveAttribute("aria-current", "page");
  await expect(nav.getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current", "page");
  // the review inbox is gone (2026-11-11: a decision is asked where the person is): no link to it, and an old link to
  // /review lands on Your work (the console redesign, P-02) rather than a 404
  await expect(nav.getByRole("link", { name: "Review inbox" })).toHaveCount(0);
  await page.goto("/review");
  await expect(page).toHaveURL(/\/work$/);
  await expect(nav.getByRole("link", { name: /^Your work/ })).toHaveAttribute("aria-current", "page");

  const missing = await page.goto("/no-such-page");
  expect(missing?.status()).toBe(404);
  await expect(page.getByTestId("page-not-found")).toContainText("There is no page here");
  await expect(page.getByTestId("page-not-found").getByRole("link", { name: "Projects" })).toHaveAttribute("href", "/projects");
  await expect(nav).toBeVisible();                                    // the sidebar stays, so the way back is there
  await page.screenshot({ path: test.info().outputPath("not-found.png") });
});

test("with no project yet, Home says so in one sentence and starts the work from a proposal", async ({ page }) => {
  // an empty read root for the DEV tenant's projects: the list is set aside for this test and put back after it
  const root = join(process.env.E2E_DATA_DIR!, "read-root", "dev");
  mkdirSync(root, { recursive: true });
  const file = join(root, "projects.json");
  const before = existsSync(file) ? readFileSync(file, "utf8") : null;
  writeFileSync(file, JSON.stringify({ projects: [] }));
  try {
    await page.goto("/");
    const empty = page.getByTestId("home-empty");
    await expect(empty).toContainText("No project yet");
    // one action, the product's own way in (the sidebar's "Start from proposal"), not a second button beside it
    const start = empty.getByRole("link", { name: "Start from proposal" });
    await expect(start).toHaveAttribute("href", "/projects/start");
    await expect(page.getByTestId("dash-new-project")).toHaveCount(1);
    await expect(page.getByTestId("dash-hero").getByRole("link")).toHaveCount(0);
    // no row of zeros and no empty panels
    await expect(page.getByTestId("kpi-projects")).toHaveCount(0);
    await expect(page.getByTestId("dash-risk")).toHaveCount(0);
    await expect(page.getByTestId("home-projects")).toHaveCount(0);
    await page.screenshot({ path: test.info().outputPath("home-empty.png") });
    await start.click();
    await expect(page).toHaveURL(/\/projects\/start$/);
  } finally {
    if (before === null) rmSync(file, { force: true }); else writeFileSync(file, before);
  }
});
