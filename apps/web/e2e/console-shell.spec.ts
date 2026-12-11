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
  await expect(steps.getByTestId("step-dataroom")).toHaveAttribute("data-state", /done|needs_you|running|not_started/);
  // the three screens (T92): Data room, MAP, Run
  for (const name of ["1 · Data room", "2 · MAP", "3 · Run"]) await expect(steps).toContainText(name);
  await expect(steps).not.toContainText("Review & sign");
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

test("T92: the three steps above each screen, the current one marked; none on a project utility page", async ({ page, request }) => {
  const id = await projectWithInputs(request, "Barramide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
  await page.setViewportSize({ width: 1440, height: 900 });
  const bar = page.getByTestId("screen-steps");
  for (const [address, current] of [["dataroom", "dataroom"], ["inputs", "dataroom"], ["map", "map"], ["plan", "map"], ["run", "run"],
                                    ["campaigns", "run"]] as const) {
    await page.goto(`/projects/${id}/${address}`);
    await expect(bar).toBeVisible();
    await expect(bar.getByRole("listitem")).toHaveCount(3);
    await expect(bar).toContainText("Data room");
    await expect(bar.getByTestId(`screen-step-${current}`)).toHaveClass(/current/);
    await expect(bar.getByTestId("screen-step-dataroom")).toHaveAttribute("data-state", /done|needs_you|running|not_started/);
  }
  await page.goto(`/projects/${id}/dataroom`);
  await page.screenshot({ path: test.info().outputPath("three-steps.png") });
  await page.goto(`/projects/${id}/history`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(bar).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/projects/${id}/dataroom`);
  await expect(bar).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("three-steps-phone.png") });
});

test("T92: the Data room is step 1 on every section, Start's old address included; a locked step says why in words",
  async ({ page, request }) => {
    const id = await projectWithInputs(request, "Stepamide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
    await page.setViewportSize({ width: 1440, height: 900 });
    const steps = page.getByRole("navigation", { name: "Project steps" });
    const room = steps.getByTestId("step-dataroom").getByRole("link");
    // the old address is a 308 to the question section (T18c), which is the Data room, step 1 of 3 (T92)
    await page.goto(`/projects/${id}/start`);
    await page.waitForURL(/\/dataroom\?section=question$/);
    await expect(room).toHaveAttribute("aria-current", "page");
    // the room's other sections stay step 1, as the rail changes the section (no new page)
    await page.getByTestId("rail-overview").click();
    await expect(room).toHaveAttribute("aria-current", "page");
    // Run has not begun and Start is not finished: locked, its reasons with no internal reference
    const run = page.getByTestId("step-run-locked");
    await expect(run).toHaveAttribute("title", /^Finish the question first: \S/);
    await expect(run).not.toHaveAttribute("title", /\((?:D-\d+|slot-first decision \d+|R\d{2})\)/);
  });
