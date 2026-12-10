// The pre-send parts of Inputs in the Data room (T18c, option b; parity v2 rows I1a, I7a, I8, I10a, I12a, D3, S10) and the
// redirects of the addresses they leave: /start and Inputs' pre-send To do, Settings and Individuals. Inputs stays the record
// page after the send (a project with values or studies is not redirected). I4 (dissolution profiles and notes) and I6a
// (observed mean curves) are already in the room and are tested in dataroom.spec.ts (`dissolution-chart`, `profile-chart`).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext } from "@playwright/test";

import { AUTH, finishStart, projectWithInputs } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");

function fixture(...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", FIXTURE, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

async function fresh(request: APIRequestContext, drug: string): Promise<string> {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: drug, extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from(`# Proposal\nPBPK modelling of ${drug}.`) } } });
  expect(made.ok()).toBeTruthy();
  return (await made.json()).data.project_id as string;
}

async function delivered(request: APIRequestContext): Promise<string> {
  const id = await fresh(request, "Exampleamide");
  await finishStart(request, id);
  const api = `/api/v1/projects/${id}/dataroom`;
  const zip = fixture("zip", mkdtempSync(join(tmpdir(), "dataroom-"))).zip as string;
  const up = await request.post(`${api}/uploads`, { headers: AUTH, multipart: {
    files: { name: "Exampleamide delivery.zip", mimeType: "application/zip", buffer: readFileSync(zip) } } });
  expect(up.ok(), await up.text()).toBeTruthy();
  expect((await request.post(`${api}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`${api}/run`, { headers: AUTH })).json()).data.state,
                    { timeout: 120_000 }).toBe("done");
  fixture("seed", join(process.env.E2E_DATA_DIR!, "read-root"), id);
  return id;
}

test("I1a: Needs you has a filter by kind and 'Only what needs me', which off lists what waits on the client", async ({ page, request }) => {
  const id = await delivered(request);
  await page.goto(`/projects/${id}/dataroom`);
  const needs = page.getByTestId("needs-you");
  await expect(needs.getByTestId("needs-filter-all")).toBeVisible();
  const all = await needs.locator("[data-testid^='need-']:not([data-testid^='need-open'])").count();
  expect(all).toBeGreaterThan(0);
  await needs.getByTestId("needs-filter-conflict").click();
  await expect(needs.locator("[data-kind]")).not.toHaveCount(0);
  await expect(needs.locator("[data-kind]:not([data-kind='conflict'])")).toHaveCount(0);
  await needs.getByTestId("needs-filter-all").click();
  await expect(needs.getByTestId("needs-waiting-client")).toHaveCount(0);
  await needs.getByTestId("needs-only").uncheck();
  await expect(needs.getByTestId("needs-waiting-client")).toBeVisible();
  // the address keeps the state: ?only=0
  await page.goto(`/projects/${id}/dataroom?only=0`);
  await expect(page.getByTestId("needs-only")).not.toBeChecked();
});

test("I10a: the wording of a data request is edited in the room and kept", async ({ page, request }) => {
  const id = await delivered(request);
  await page.goto(`/projects/${id}/dataroom?section=requests`);
  const first = page.locator("[data-testid^='request-'][data-testid$='-reword']").first();
  await expect(first).toBeVisible();
  const code = (await first.getAttribute("data-testid"))!.replace(/-reword$/, "");
  await first.click();
  await page.getByTestId(`${code}-wording-input`).fill("Please send the QC dissolution table, with the medium and the lot.");
  await page.getByTestId(`${code}-wording-save`).click();
  await expect(page.getByTestId(`${code}-wording`)).toContainText("QC dissolution table");
  await page.reload();
  await expect(page.getByTestId(`${code}-wording`)).toContainText("QC dissolution table");
});

test("I7a: the brief's populations are added and shown in the room's question section (the same brief as Inputs)", async ({ page, request }) => {
  const id = await fresh(request, "Popamide");
  await page.goto(`/projects/${id}/dataroom?section=question`);
  const list = page.getByTestId("room-populations");
  await expect(list).toBeVisible();
  await expect(list).toContainText("The populations the proposal names");
  await list.getByTestId("room-populations-add").click();
  await list.getByTestId("edit-populations[0].age_range").click();
  await list.getByTestId("input-populations[0].age_range").fill("18 to 45 years");
  await list.getByTestId("save-populations[0].age_range").click();
  await expect(list.getByTestId("room-populations-0")).toContainText("18 to 45 years");
  // the same brief Inputs reads: it holds the value after a reload
  await page.reload();
  await expect(page.getByTestId("room-populations-0")).toContainText("18 to 45 years");
});

test("I8: the settings and the solver per study are shown in the room", async ({ page, request }) => {
  const id = await projectWithInputs(request, "Settleamide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
  await page.goto(`/projects/${id}/dataroom?section=settings`);
  await expect(page.getByTestId("sim-settings")).toBeVisible();
  await expect(page.getByTestId("sim-settings-card")).toContainText("PK-Sim's default calculation methods");
  await expect(page.getByTestId("solver-iv-100")).toContainText("PK-Sim's defaults");
  await page.screenshot({ path: test.info().outputPath("room-settings.png"), fullPage: true });
});

test("I12a, S10: the status strip names each step and what waits on the person; Start is the room's question section", async ({ page, request }) => {
  const id = await fresh(request, "Stripamide");
  await page.goto(`/projects/${id}/dataroom`);
  const strip = page.getByTestId("room-status-strip");
  await expect(strip).toBeVisible();
  for (const step of ["start", "inputs", "review", "run"]) await expect(strip.getByTestId(`status-step-${step}`)).toBeVisible();
  await expect(strip.getByTestId("status-step-start").getByRole("link")).toHaveAttribute("href", `/projects/${id}/dataroom?section=question`);
  await expect(strip.getByTestId("status-step-inputs").getByRole("link")).toHaveAttribute("href", `/projects/${id}/inputs`);
});

test("D3: the data plan's To do items link to the room's Needs you; the record-page areas stay on Inputs", async ({ page, request }) => {
  const id = await projectWithInputs(request, "Linkamide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
  await page.goto(`/projects/${id}/dataroom?section=needs`);
  const links = page.getByTestId("data-plan").locator("[data-testid^='plan-item-open-']");
  await expect(links.first()).toBeVisible();
  const hrefs = await links.evaluateAll((els) => els.map((e) => e.getAttribute("href")!));
  for (const h of hrefs) expect(h).toMatch(new RegExp(`/projects/${id}/(inputs\\?tab=(compound|formulations|studies)|dataroom$)`));
});

test("redirects: /start and Inputs' pre-send To do, Settings and Individuals go to the room; after the send Inputs stays", async ({ page, request }) => {
  const id = await fresh(request, "Redirectamide");
  const start = await request.get(`/projects/${id}/start`, { maxRedirects: 0 });
  expect(start.status()).toBe(308);
  expect(start.headers()["location"]).toContain(`/projects/${id}/dataroom?section=question`);
  await page.goto(`/projects/${id}/inputs?tab=todo&only=1&status=decision`);
  await expect(page).toHaveURL(new RegExp(`/projects/${id}/dataroom\\?only=1&status=decision$`));
  await page.goto(`/projects/${id}/inputs?tab=settings`);
  await expect(page).toHaveURL(new RegExp(`/projects/${id}/dataroom\\?section=settings$`));
  await expect(page.getByTestId("sim-settings")).toBeVisible();
  await page.goto(`/projects/${id}/inputs?tab=individuals`);
  await expect(page).toHaveURL(new RegExp(`/projects/${id}/dataroom\\?section=question$`));
  // after the send (the project holds values and studies) Inputs is the record page: no redirect, its tabs keep working
  const held = await projectWithInputs(request, "Recordamide", [{ study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }]);
  for (const tab of ["todo", "settings", "individuals"]) {
    await page.goto(`/projects/${held}/inputs?tab=${tab}`);
    await expect(page).toHaveURL(new RegExp(`/projects/${held}/inputs\\?tab=${tab}`));
  }
  // the other Inputs areas are never redirected, sent or not
  await page.goto(`/projects/${id}/inputs?tab=compound`);
  await expect(page).toHaveURL(new RegExp(`/projects/${id}/inputs\\?tab=compound`));
});
