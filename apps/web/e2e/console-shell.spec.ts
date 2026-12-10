// The console shell (docs/plans/2026-11-23-console-redesign-implementation.md, slice 1; design-review/DESIGN_SYSTEM.md
// §4, §7): on a desktop the side navigation is fixed and shows the project's steps; on a phone it is a menu the page bar
// opens (the Graphite layout, R2). Every page's heading, names, width and target sizes are checked by acceptance.spec.ts (slice 10), at 1440 and
// 390 px, with the helpers of fixtures/a11y.ts this spec used to hold.
import { expect, test } from "@playwright/test";

import { projectWithInputs } from "./fixtures/inputs";

test("the shell: fixed navigation with the project's steps on a desktop, a menu on a phone", async ({ page, request }) => {
  const id = await projectWithInputs(request, "Shellamide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/projects/${id}/inputs`);
  const steps = page.getByRole("navigation", { name: "Project steps" });
  await expect(steps).toBeVisible();
  await expect(steps.getByTestId("step-start")).toHaveAttribute("data-state", /done|needs_you|running|not_started/);
  await expect(page.getByTestId("nav-inputs")).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("navigation", { name: "Breadcrumbs" })).toContainText("Inputs");
  await expect(page.getByTestId("nav-menu")).toBeHidden();                      // no menu button on a desktop
  await page.screenshot({ path: test.info().outputPath("shell-desktop.png") });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await expect(page.getByTestId("sidebar")).toBeHidden();                       // closed until asked for
  await page.getByTestId("nav-menu").click();
  await expect(page.getByTestId("nav-menu")).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("nav-library")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("shell-phone-menu.png") });
  await page.getByTestId("nav-library").click();                               // a choice closes the menu
  await page.waitForURL(/\/library$/);
  await expect(page.getByTestId("sidebar")).toBeHidden();
});

test("UX-03 ST-35, ST-36: the room's question section is step 1 · Start in the side navigation; a locked step says why in words",
  async ({ page, request }) => {
    const id = await projectWithInputs(request, "Stepamide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
    await page.setViewportSize({ width: 1440, height: 900 });
    const steps = page.getByRole("navigation", { name: "Project steps" });
    const start = steps.getByTestId("step-start").getByRole("link");
    // the old address is a 308 to the question section (T18c), where Start is the current step, not the Data room
    await page.goto(`/projects/${id}/start`);
    await page.waitForURL(/\/dataroom\?section=question$/);
    await expect(start).toHaveAttribute("aria-current", "page");
    await expect(page.getByTestId("nav-dataroom")).not.toHaveAttribute("aria-current", "page");
    // the rest of the room is the Data step, followed as the rail changes the section (no new page)
    await page.getByTestId("rail-overview").click();
    await expect(page.getByTestId("nav-dataroom")).toHaveAttribute("aria-current", "page");
    await expect(start).not.toHaveAttribute("aria-current", "page");
    await page.getByTestId("rail-question").click();
    await expect(start).toHaveAttribute("aria-current", "page");
    // Run has not begun and Start is not finished: locked, its reasons with no internal reference
    const run = page.getByTestId("step-run-locked");
    await expect(run).toHaveAttribute("title", /^Finish Start first: \S/);
    await expect(run).not.toHaveAttribute("title", /\((?:D-\d+|slot-first decision \d+|R\d{2})\)/);
  });
