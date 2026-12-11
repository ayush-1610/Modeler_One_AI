// Controls a person may use (UX-09, H1 plan Task 6, audit R06 / C36): only a project's owner changes it; the people it is
// shared with read it and a reviewer among them still signs. Where the person may not change it, the Data room, Inputs
// and Run say so once and show their primary write buttons disabled instead of offering what the API refuses; when the
// reads fail, the controls stay and the API decides. The pure tests of lib/may-change.ts run without a server. The DEV
// sign-in owns every project, so the browser is given the members read of a project shared with a reviewer to read (the
// API's own `you_change_it: false`); every other read is the real API's.
import { expect, test, type Page } from "@playwright/test";

import { mayChange } from "../lib/may-change";
import { AUTH, projectWithInputs } from "./fixtures/inputs";

const CURATOR = ["modeler-viewer", "modeler-curator"];
const REVIEWER = ["modeler-viewer", "modeler-reviewer"];

test.describe("mayChange (pure)", () => {
  test("the owner changes the project", () => {
    expect(mayChange({ you_change_it: true }, CURATOR, false)).toBe("yes");
    expect(mayChange({ you_change_it: true }, REVIEWER, false)).toBe("yes");
  });

  test("a member it is shared with reads it", () => {
    expect(mayChange({ you_change_it: false }, CURATOR, false)).toBe("no");
    expect(mayChange({ you_change_it: false }, REVIEWER, false)).toBe("no");     // signs on Review & sign, changes nothing
    expect(mayChange({}, CURATOR, false)).toBe("no");                             // no word that they change it
  });

  test("a role that only reads changes no project, whatever the members say", () => {
    expect(mayChange({ you_change_it: true }, ["modeler-viewer"], false)).toBe("no");
    expect(mayChange({ you_change_it: true }, ["modeler-qa"], false)).toBe("no");
    expect(mayChange(null, ["modeler-viewer"], true)).toBe("no");                 // the roles alone settle it
  });

  test("a failed read leaves the controls and the API decides", () => {
    expect(mayChange(null, null, true)).toBe("unknown");
    expect(mayChange(null, CURATOR, true)).toBe("unknown");
    expect(mayChange({ you_change_it: true }, null, true)).toBe("unknown");
  });

  test("still reading: unknown, not a verdict", () => {
    expect(mayChange(null, null, false)).toBe("unknown");
    expect(mayChange({ you_change_it: true }, null, false)).toBe("unknown");
  });
});

/** The members read of a project shared with this person to read, its owner Ana (the API's own answer for a member). */
async function sharedToRead(page: Page) {
  await page.route("**/api/v1/projects/*/members", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, data: { ...real.data, managed: true, owner: "ana", owner_name: "Ana", you_change_it: false } } });
  });
}

test("shared to read: the Data room and Inputs say so and hold their write buttons; Review & sign still signs", async ({ page, request }) => {
  const projectId = await projectWithInputs(request, "Readamide", [{ study_id: "iv-250", route: "iv_infusion", dose_mg: 250 }]);
  const base = `/projects/${projectId}`;

  // the owner: no notice, the controls offered
  await page.goto(`${base}/dataroom`);
  await expect(page.getByTestId("dataroom-run")).toBeVisible();
  await expect(page.getByTestId("dataroom-upload")).toBeEnabled();
  await expect(page.getByTestId("read-only-notice")).toHaveCount(0);

  await sharedToRead(page);
  await page.goto(`${base}/dataroom`);
  await expect(page.getByTestId("read-only-notice")).toContainText("only the owner, Ana, changes it");
  await expect(page.getByTestId("read-only-notice")).toContainText("still signs its plan on the MAP");
  await expect(page.getByTestId("read-only-notice")).toHaveCount(1);
  // the room (in its Suspense) hydrates after the page's notice: on a loaded machine its held fieldset can take longer
  // than the default 5 s to take the answer the notice already shows (seen at load 36; T92)
  await expect(page.getByTestId("section-overview")).toBeVisible({ timeout: 20_000 });          // the room itself is read
  await expect(page.getByTestId("dataroom-run")).toBeDisabled({ timeout: 20_000 });
  await expect(page.getByTestId("dataroom-upload")).toBeDisabled({ timeout: 20_000 });
  await page.screenshot({ path: test.info().outputPath("ux09-dataroom.jpg"), type: "jpeg", quality: 70 });

  await page.goto(`${base}/inputs?tab=studies`);
  await expect(page.getByTestId("read-only-notice")).toContainText("Ana");
  await expect(page.getByTestId("read-only-notice")).toHaveCount(1);
  await expect(page.getByTestId("inputs-add-data")).toBeDisabled();
  await expect(page.getByText("iv-250").first()).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("ux09-inputs.jpg"), type: "jpeg", quality: 70 });

  // a reviewer the project is shared with still signs: Review & sign holds nothing (the Part 11 path)
  await page.goto(`${base}/plan`);
  await expect(page.getByTestId("node-S1")).toContainText("iv-250");
  await expect(page.getByTestId("approve-and-sign")).toBeVisible();
  await expect(page.getByTestId("read-only-notice")).toHaveCount(0);
});

test("shared to read: Run says so and holds \"Prepare the plan\"", async ({ page, request }) => {
  const created = await request.post("/api/v1/projects", { headers: AUTH, data: {
    name: `Runamide ${Date.now()}`, compound: "Runamide", question: "First-in-human dose from IV disposition", model_risk: "medium" } });
  expect(created.ok(), await created.text()).toBeTruthy();
  const projectId = (await created.json()).data.id as string;
  // an uploaded study: Run offers "Prepare the plan" (illustrative software test data, no simulation)
  const studies = await request.post(`/api/v1/projects/${projectId}/studies`, { headers: AUTH, data: { studies: [{
    study_id: "iv", reference: "Illustrative IV profile (not clinical data)", origin: "ILLUSTRATIVE", route: "iv_bolus",
    dose_mg: 250, infusion_time_min: 5, formulation: "solution", food_state: "fasted", n: 12, n_timepoints: 4,
    profile: { times: [5, 30, 120, 480], values: [45, 24, 7, 0.35], time_unit: "min", unit: "µmol/l" } }] } });
  expect(studies.ok(), await studies.text()).toBeTruthy();
  const run = `/projects/${projectId}/campaigns`;

  await page.goto(run);                                                       // the owner
  await expect(page.getByRole("button", { name: "Prepare the plan" })).toBeEnabled();
  await expect(page.getByTestId("read-only-notice")).toHaveCount(0);

  await sharedToRead(page);
  await page.goto(run);
  await expect(page.getByTestId("read-only-notice")).toContainText("Ana");
  await expect(page.getByRole("button", { name: "Prepare the plan" })).toBeDisabled();
  await page.screenshot({ path: test.info().outputPath("ux09-run.jpg"), type: "jpeg", quality: 70 });
});

test("a failed members read leaves the controls: the API decides", async ({ page, request }) => {
  const created = await request.post("/api/v1/projects", { headers: AUTH, data: { name: `Failamide ${Date.now()}`, compound: "Failamide" } });
  const projectId = (await created.json()).data.id as string;
  await page.route("**/api/v1/projects/*/members", (route) => route.fulfill({ status: 503, json: { detail: "not configured" } }));
  const refused = page.waitForResponse((r) => r.url().endsWith("/members") && r.status() === 503);
  await page.goto(`/projects/${projectId}/dataroom`);
  await refused;
  await expect(page.getByTestId("dataroom-drop")).toBeVisible();
  await expect(page.getByTestId("dataroom-upload")).toBeEnabled();
  await expect(page.getByTestId("read-only-notice")).toHaveCount(0);
});
