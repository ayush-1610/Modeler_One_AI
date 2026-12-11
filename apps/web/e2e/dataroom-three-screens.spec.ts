// T92, Screen 1 of the three: the Data room before the send. The rail is regrouped slot-first on the page (no API change):
// Question and model risk · What PK-Sim needs (the slot map first, then each building block) · Evidence and sources · Send
// to PK-Sim · Sent to PK-Sim, the record shown once Inputs is reachable (D1). Every `?section=` id and old id still opens its
// section. The status strip keeps its step chips (the owner's hold on DR-16) and says whether the data is sent yet.
// Role-true: where the person may not change the project, the room's write controls are drawn disabled and one notice says
// so (the owner's hold: nothing stops being drawn until the owner rules).
// The states: no file, read, read only, a room read error. Software test data (made-up compounds), no LLM, no engine.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");
const SHOTS = process.env.T92_SHOTS;
const shot = (name: string) => (SHOTS ? join(SHOTS, name) : test.info().outputPath(name));

test.use({ viewport: { width: 1440, height: 1000 } });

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

/** The made-up Exampleamide's delivery, read and seeded (as dataroom-pre-send.spec.ts brings it). */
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

/** The members read of a project shared with this person to read, its owner Ana (the API's own answer for a member). */
async function sharedToRead(page: Page) {
  await page.route("**/api/v1/projects/*/members", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, data: { ...real.data, managed: true, owner: "ana", owner_name: "Ana", you_change_it: false } } });
  });
}

const rail = (page: Page) => page.getByTestId("dataroom-rail");

test("the rail is slot-first; old ids open their section; the record shows once Inputs is reachable (D1)", async ({ page, request }) => {
  const id = await fresh(request, "Railamide");
  await page.goto(`/projects/${id}/dataroom`);
  // the empty room: no file yet, the drop zone first
  await expect(page.getByTestId("section-finding")).toContainText("No file yet");
  const groups = rail(page).locator("[data-testid^='rail-group-']");
  await expect(groups).toHaveCount(4);                                          // no record: Start open, nothing held
  expect(await groups.evaluateAll((els) => els.map((e) => e.getAttribute("data-testid")))).toEqual(
    ["rail-group-question", "rail-group-pksim", "rail-group-evidence", "rail-group-send"]);
  await expect(page.getByTestId("rail-group-question")).toContainText("Question and model risk");
  // What PK-Sim needs: the slot map is the spine, then each building block by its name
  const pksim = page.getByTestId("rail-group-pksim").locator("button");
  expect(await pksim.evaluateAll((els) => els.map((e) => e.lastElementChild?.textContent))).toEqual(["Every input, by building block", "Compound", "Formulation: the products",
    "Formulation: the release", "Administration, individuals and events", "Observed data", "Simulation settings"]);
  expect(await page.getByTestId("rail-group-evidence").locator("button").evaluateAll((els) => els.map((e) => e.getAttribute("data-testid"))))
    .toEqual(["rail-other_dissolution", "rail-other_analytes", "rail-files", "rail-requests"]);
  await expect(page.getByTestId("rail-group-send")).toContainText("Send to PK-Sim");
  await expect(page.getByTestId("rail-scenarios")).toBeVisible();
  // the mobile select holds the same sections
  await expect(page.getByTestId("dataroom-section-select").locator("optgroup")).toHaveCount(4);
  await page.screenshot({ path: shot("room-empty-rail.png"), fullPage: true });

  // the status strip: its step chips as before (DR-16, the owner's hold), what waits on the person, and not sent yet
  const strip = page.getByTestId("room-status-strip");
  await expect(strip.locator("[data-testid^='status-step-']")).toHaveCount(4);
  await expect(strip.getByTestId("status-waiting")).toContainText("waits on you:");
  await expect(strip.getByTestId("status-send")).toContainText("Not sent to PK-Sim yet");
  await strip.getByTestId("status-send-open").click();
  await expect(page).toHaveURL(new RegExp(`/projects/${id}/dataroom\\?section=scenarios$`));
  await expect(page.getByTestId("section-scenarios")).toBeVisible();

  // every old address still opens the section that holds it; the record's address waits until it is shown
  await page.goto(`/projects/${id}/dataroom?section=clinical`);
  await expect(page.getByTestId("section-design")).toBeVisible();
  await expect(page.locator(".dr-title")).toHaveText("Administration, individuals and events");
  await page.goto(`/projects/${id}/dataroom?section=sent`);
  await expect(page.getByTestId("section-overview")).toBeVisible();

  // Start done: Inputs is reachable, so the record closes the rail (D1), and ?section=sent&tab= opens it
  await finishStart(request, id);
  await page.goto(`/projects/${id}/dataroom?section=sent&tab=studies`);
  await expect(page.getByTestId("rail-group-sent")).toContainText("Sent to PK-Sim");
  await expect(page.getByTestId("section-sent")).toBeVisible();
  await expect(page.getByTestId("sent-record")).toBeVisible();
  await page.screenshot({ path: shot("room-sent-record.png"), fullPage: true });
});

/** Every control a locator finds is drawn, and disabled (the owner's hold: drawn, never hidden). */
async function allDisabled(found: ReturnType<Page["locator"]>, atLeast = 1) {
  if (atLeast > 0) await expect(found.first()).toBeVisible();          // drawn (the card may still be reading the brief)
  expect(await found.count()).toBeGreaterThanOrEqual(atLeast);
  for (const one of await found.all()) await expect(one).toBeDisabled();
}

test("a read room: sections fill in; read only, the write controls are drawn disabled and one notice says so", async ({ page, request }) => {
  test.setTimeout(5 * 60_000);
  const id = await delivered(request);
  // the owner: the write controls are there
  await page.goto(`/projects/${id}/dataroom?section=question`);
  await expect(page.getByTestId("question-card")).toBeVisible();
  await expect(page.getByTestId("risk-save")).toBeVisible();
  await page.goto(`/projects/${id}/dataroom?section=scenarios`);
  await expect(page.getByTestId("publish-reason")).toBeVisible();
  await page.screenshot({ path: shot("room-send.png"), fullPage: true });
  await page.goto(`/projects/${id}/dataroom?section=design`);
  await expect(page.locator("[data-testid='exclude-open']").first()).toBeVisible();
  await page.locator("[data-testid='exclude-open']").first().click();
  // N-03: a neutral example, never one project's answer
  await expect(page.getByTestId("exclude-reason").first()).toHaveAttribute("placeholder", "for example: vomited within 2 × Tmax; a protocol deviation");
  await page.screenshot({ path: shot("room-design-exclude.png"), fullPage: true });

  // shared to read: one notice; the room is read, its write controls are drawn and held disabled
  await sharedToRead(page);
  await page.goto(`/projects/${id}/dataroom`);
  await expect(page.getByTestId("read-only-notice")).toHaveCount(1);
  await expect(page.getByTestId("section-overview")).toBeVisible();
  await expect(page.getByTestId("needs-you")).toBeVisible();
  await allDisabled(page.locator("[data-testid^='need-take-']"), 0);
  await page.goto(`/projects/${id}/dataroom?section=question`);
  await expect(page.getByTestId("question-card")).toBeVisible();
  await allDisabled(page.getByTestId("question-edit"));
  await allDisabled(page.getByTestId("brief-read"));
  await allDisabled(page.getByTestId("risk-save"));
  await allDisabled(page.locator("[data-testid^='edit-']"));
  await allDisabled(page.getByTestId("room-products-add"));
  await allDisabled(page.getByTestId("route-add"));
  await allDisabled(page.getByTestId("decision-accept"), 0);
  await page.screenshot({ path: shot("room-read-only-question.png"), fullPage: true });
  await page.goto(`/projects/${id}/dataroom?section=design`);
  await allDisabled(page.getByTestId("exclude-open"));
  await page.goto(`/projects/${id}/dataroom?section=scenarios`);
  await expect(page.getByTestId("publish")).toBeVisible();                       // what would be sent is read
  await allDisabled(page.getByTestId("publish-reason").locator("button"));
  await allDisabled(page.getByTestId("publish-send"));
  await expect(page.getByTestId("publish-send")).toHaveAccessibleDescription("Only the project's owner sends it");
  await allDisabled(page.locator("[data-testid^='enter-open-'], [data-testid^='pick-open-'], [data-testid^='withdraw-open-']"), 0);
  await page.screenshot({ path: shot("room-read-only-send.png"), fullPage: true });
  await page.goto(`/projects/${id}/dataroom?section=requests`);
  await allDisabled(page.locator("[data-testid$='-reword']"), 0);
});

test("N-05: no observed dataset to send says why", async ({ page, request }) => {
  const id = await fresh(request, "Datasetamide");
  await page.goto(`/projects/${id}/dataroom?section=scenarios`);
  await expect(page.getByTestId("publish-counts")).toContainText("0 observed datasets will be sent");
  await expect(page.getByTestId("publish-no-datasets")).toHaveText("No observed dataset: no study was read from the files yet.");
});

test("a room read error is said, and the page stays", async ({ page, request }) => {
  const id = await fresh(request, "Erroramide");
  await page.route(`**/api/v1/projects/${id}/dataroom`, (route) =>
    route.request().method() === "GET" ? route.fulfill({ status: 503, json: { detail: "the room is not available" } }) : route.fallback());
  await page.goto(`/projects/${id}/dataroom`);
  await expect(page.getByTestId("dataroom").getByRole("alert").first()).toBeVisible();
  await expect(page.getByTestId("dataroom-rail")).toHaveCount(0);
  await expect(page.getByTestId("dataroom-drop")).toBeVisible();                  // the delivery's way in stays
  await page.screenshot({ path: shot("room-read-error.png"), fullPage: true });
});
