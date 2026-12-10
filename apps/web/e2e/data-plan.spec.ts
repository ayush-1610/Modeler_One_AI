// The Data plan in the Data room (T18a, parity rows D1 to D4 of docs/tasks/T18-parity.md; P-13b, read-mostly): which data
// the project's applications require, who provides each item and whether it is covered, from the requirements derived from
// the brief. Nothing is edited on it: each item opens the area of Inputs where it is settled. The old address answers 308.
import { expect, test } from "@playwright/test";

import { AUTH, projectWithInputs } from "./fixtures/inputs";

test("D1 to D3: the room's Data plan lists each requirement with its provider and status, and edits nothing", async ({ page, request }) => {
  const id = await projectWithInputs(request, "Planlistamide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
  await page.goto(`/projects/${id}/dataroom?section=needs`);
  await expect(page.getByTestId("section-needs")).toBeVisible();
  // D1: the requirements, with a status filter
  const rows = page.getByTestId("data-plan").locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  expect(await rows.count()).toBeGreaterThan(0);
  await page.getByTestId("data-plan-status").selectOption("SATISFIED");
  await page.getByTestId("data-plan-status").selectOption("");
  // D2: who provides each item and whether it is covered
  await expect(page.getByTestId("data-plan").getByRole("columnheader", { name: /Who provides it/ })).toBeVisible();
  await expect(page.getByTestId("data-plan").getByRole("columnheader", { name: /Status/ })).toBeVisible();
  // D3: every item says where it is settled, a link into Inputs
  const first = page.getByTestId("data-plan").locator('[data-testid^="plan-item-open-"]').first();
  await expect(first).toHaveAttribute("href", new RegExp(`/projects/${id}/inputs\\?tab=`));
  // read-mostly: no edit control
  await expect(page.getByTestId("data-plan").getByRole("button", { name: /save|set|edit|change|confirm/i })).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("data-plan-in-room.png"), fullPage: true });
  // the sidebar no longer lists a separate Data plan page
  await expect(page.getByTestId("nav-data-plan")).toHaveCount(0);
});

test("D4: with no plan yet the section says so and links to Start", async ({ page, request }) => {
  const made = await request.post("/api/v1/projects", { headers: AUTH, data: { name: `Emptyplan ${Date.now()}`, compound: "Emptyplanamide" } });
  expect(made.ok()).toBeTruthy();
  const id = (await made.json()).data.id as string;
  await page.goto(`/projects/${id}/dataroom?section=needs`);
  await expect(page.getByTestId("data-plan-none")).toBeVisible();
  await expect(page.getByTestId("data-plan-none").getByRole("link", { name: "Go to the question" })).toHaveAttribute("href", `/projects/${id}/dataroom?section=question`);
});

test("the old /data-plan address answers 308 to the room's section", async ({ request }) => {
  const res = await request.get("/projects/any-project/data-plan", { maxRedirects: 0 });
  expect(res.status()).toBe(308);
  expect(res.headers()["location"]).toContain("/projects/any-project/dataroom?section=needs");
});
