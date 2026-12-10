// Start's signed features the `/start` redirect hid, restored in the Data room's question section (UX-25; parity v2 S7b,
// S3b, S6, I3c): "Fill from the Data room", the elimination and transport pathways (whose last draft or open question the
// send waits on), the intake agent's status, and the brief's products. On the Exampleamide delivery (software test data,
// `fixtures/dataroom.py`); agents are off, as in the other browser flows: code reads the proposal and drafts.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { AUTH, START_DONE } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");

const PROPOSAL = `Technical proposal: PBPK modelling support for Exampleamide Tablets

1. Objective
The objective of this work is to develop and verify a PBPK model of exampleamide.

2. The drug
Exampleamide is a BCS Class I compound.
It is metabolized mainly by CYP3A4, and about 30% of a dose is excreted unchanged in urine.
`;

function fixture(...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", FIXTURE, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

function ask(id: string, field: string, text: string) {
  execFileSync("uv", ["run", "python", join(__dirname, "fixtures", "agent_question.py"), join(process.env.E2E_DATA_DIR!, "read-root"),
                      id, field, text], { cwd: REPO });
}

/** A project whose proposal code has read (agents off), with the Exampleamide delivery read and seeded in its room. */
async function delivered(request: APIRequestContext): Promise<string> {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "true",
    files: { name: "Technical proposal.md", mimeType: "text/markdown", buffer: Buffer.from(PROPOSAL) } } });
  expect(made.ok(), await made.text()).toBeTruthy();
  const id = (await made.json()).data.project_id as string;
  await expect.poll(async () => (await (await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH })).json())
    .data.extraction_running, { timeout: 60_000 }).toBe(false);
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

type Rec = { value: unknown; status: string };
type Brief = { fields: Record<string, Rec>; groups: Record<string, Record<string, Rec>[]>;
               questions: { id: string; field: string; status: string }[] };

async function brief(request: APIRequestContext, id: string): Promise<Brief> {
  return (await (await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH })).json()).data.brief as Brief;
}

async function startReasons(request: APIRequestContext, id: string): Promise<string[]> {
  const steps = (await (await request.get(`/api/v1/projects/${id}/steps`, { headers: AUTH })).json()).data.steps as
    { step: string; state: string; reasons: string[] }[];
  return steps.find((s) => s.step === "start")!.reasons;
}

async function sendBlocked(request: APIRequestContext, id: string): Promise<string[]> {
  const got = await request.get(`/api/v1/projects/${id}/dataroom/publication`, { headers: AUTH });
  expect(got.ok(), await got.text()).toBeTruthy();
  return (await got.json()).data.blocked as string[];
}

/** Start finished by a person but for the pathways: every other draft confirmed, the rest of Start entered. */
async function allButPathways(request: APIRequestContext, id: string) {
  const done = await request.put(`/api/v1/projects/${id}/brief`, { headers: AUTH,
    data: { changes: START_DONE.map((c) => ({ ...c, status: "EDITED" })) } });
  expect(done.ok(), await done.text()).toBeTruthy();
  const b = await brief(request, id);
  const others = Object.entries(b.fields).filter(([path, r]) => r.status === "DRAFTED" && !path.startsWith("scope.pathways"))
    .map(([path]) => ({ path, status: "CONFIRMED" }));
  const groups = Object.entries(b.groups).flatMap(([g, items]) => items.flatMap((item, i) => Object.entries(item)
    .filter(([, r]) => r.status === "DRAFTED").map(([f]) => ({ path: `${g}[${i}].${f}`, status: "CONFIRMED" }))));
  if (others.length + groups.length) {
    const confirmed = await request.put(`/api/v1/projects/${id}/brief`, { headers: AUTH, data: { changes: [...others, ...groups] } });
    expect(confirmed.ok(), await confirmed.text()).toBeTruthy();
  }
}

async function question(page: Page, id: string) {
  await page.goto(`/projects/${id}/dataroom?section=question`);
  await expect(page.getByTestId("brief-questions")).toBeVisible();
}

test("S7b: 'Fill from the Data room' is offered once the card is confirmed, and drafts the brief from the room", async ({ page, request }) => {
  const id = await delivered(request);
  await question(page, id);
  // the room's card is not confirmed yet: the brief has nothing of the room's to draft (the endpoint answers 409)
  await expect(page.getByTestId("brief-fill-from-room")).toHaveCount(0);
  await page.getByTestId("question-confirm").click();
  await expect(page.getByTestId("question-confirmed")).toBeVisible();
  const fill = page.getByTestId("brief-fill-from-room");
  await expect(fill).toBeVisible();
  // beside "Read the proposal again", in "The drug and the brief"
  await expect(page.getByTestId("brief-drug").getByTestId("brief-read")).toBeVisible();
  const called = page.waitForResponse((r) => r.url().endsWith(`/projects/${id}/brief:from-dataroom`) && r.request().method() === "POST");
  await fill.click();
  expect((await called).status()).toBe(200);
  await expect(page.getByTestId("brief-notice")).toContainText(/The Data room drafted \d+ fields? into the brief|Nothing new from the Data room/);
  // what the confirmed card states is in the brief, written by code from the room
  const b = await brief(request, id);
  expect(b.fields["qoi.text"].value).toBeTruthy();
  // the page for the record: the button and its notice, the intake status, then (below the model risk) the pathways and
  // the products in "What is modelled"
  await page.setViewportSize({ width: 1280, height: 2600 });
  await page.getByTestId("brief-drug").evaluate((el) => el.scrollIntoView({ block: "start" }));
  // into the run's own output folder: a run never rewrites the committed docs screenshot
  await page.screenshot({ path: test.info().outputPath("ux25-dataroom-question.jpg"), quality: 70 });
});

test("S3b: a pathways-only last draft is confirmed in 'What is modelled', and the send no longer waits on Start", async ({ page, request }) => {
  const id = await delivered(request);
  const drafted = await brief(request, id);
  expect(drafted.fields["scope.pathways"].status, "code drafts the pathways from the proposal").toBe("DRAFTED");
  await allButPathways(request, id);
  const reasons = await startReasons(request, id);
  expect(reasons.length).toBeGreaterThan(0);
  expect(reasons.every((r) => /pathways/i.test(r)), reasons.join("; ")).toBeTruthy();
  expect((await sendBlocked(request, id)).some((b) => /^Start is not finished: .*pathways/i.test(b))).toBeTruthy();

  await question(page, id);
  const row = page.getByTestId("what-modelled").getByTestId("start-field-pathways");
  await expect(row).toBeVisible();
  await expect(row.getByTestId("pathway-list")).toContainText("CYP3A4");
  await row.getByTestId("confirm-pathways").click();
  await expect(row.getByTestId("confirm-pathways")).toHaveCount(0);
  await expect.poll(() => startReasons(request, id)).toEqual([]);
  expect((await sendBlocked(request, id)).filter((b) => b.startsWith("Start is not finished"))).toEqual([]);

  // an open question on the pathways (the intake agent's) holds the send again; it is answered where the pathways are
  ask(id, "scope.pathways", "Is CYP3A4 the only enzyme the label names?");
  await page.reload();
  const asked = page.getByTestId("what-modelled").getByTestId("start-field-pathways");
  await expect(asked.getByText("Is CYP3A4 the only enzyme the label names?")).toBeVisible();
  expect((await sendBlocked(request, id)).some((b) => b.startsWith("Start is not finished"))).toBeTruthy();
  await asked.getByPlaceholder("The answer, or why it is acceptable").fill("Yes, CYP3A4 only, per the proposal");
  await asked.getByRole("button", { name: "Answer", exact: true }).click();
  await expect(page.getByText("Is CYP3A4 the only enzyme the label names?")).toHaveCount(0);
  await expect.poll(() => startReasons(request, id)).toEqual([]);
  expect((await sendBlocked(request, id)).filter((b) => b.startsWith("Start is not finished"))).toEqual([]);
});

test("S3b: the pathways are changed in the room and held by the brief", async ({ page, request }) => {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Pathamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nPBPK modelling of Pathamide.") } } });
  const id = (await made.json()).data.project_id as string;
  await question(page, id);
  const row = page.getByTestId("start-field-pathways");
  await row.getByTestId("edit-pathways").click();
  await row.getByTestId("pathway-name-0").fill("CYP2D6");
  await row.getByTestId("pathway-save").click();
  await expect(row.getByTestId("pathway-list")).toContainText("CYP2D6");
  await page.reload();
  await expect(page.getByTestId("start-field-pathways").getByTestId("pathway-list")).toContainText("CYP2D6");
  const b = await brief(request, id);
  expect(b.fields["scope.pathways_stated"].value).toEqual(["CYP2D6"]);
  expect(b.fields["scope.pathways"].value).toEqual(["hepatic_metabolism"]);
});

test("S6: the intake agent's status shows in 'The drug and the brief' when agents are off on the server", async ({ page, request }) => {
  const id = await delivered(request);
  const view = (await (await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH })).json()).data as { agents: { enabled: boolean } };
  expect(view.agents.enabled, "the browser flows run with no LLM provider").toBe(false);
  await question(page, id);
  const status = page.getByTestId("brief-drug").getByTestId("brief-intake");
  await expect(status).toContainText("The intake agent is off on this server");
  await expect(status).toContainText("ICH M15 rule (UNVERIFIED)");
});

test("I3c: the brief's products (dosage form, strength, release) are added and changed in the room", async ({ page, request }) => {
  const id = await delivered(request);
  await question(page, id);
  const list = page.getByTestId("room-products");
  await expect(list).toContainText("The products the proposal names");
  const before = (await brief(request, id)).groups.products?.length ?? 0;
  await list.getByTestId("room-products-add").click();
  const name = `products[${before}].name`;
  await list.getByTestId(`edit-${name}`).click();
  await list.getByTestId(`input-${name}`).fill("Exampleamide 50 mg tablet");
  await list.getByTestId(`save-${name}`).click();
  // the brief is read again after the save: its row is drawn anew, then changed
  await expect(list.getByTestId(`room-products-${before}`)).toContainText("Exampleamide 50 mg tablet");
  await expect(list.getByTestId(`edit-${name}`)).toBeVisible();
  const form = `products[${before}].dosage_form`;
  await list.getByTestId(`edit-${form}`).click();
  await list.getByTestId(`input-${form}`).fill("film-coated tablet");
  await list.getByTestId(`save-${form}`).click();
  await expect(list.getByTestId(`room-products-${before}`)).toContainText("film-coated tablet");
  await page.reload();
  await expect(page.getByTestId("room-products").getByTestId(`room-products-${before}`)).toContainText("film-coated tablet");
  const item = (await brief(request, id)).groups.products[before];
  expect(item.name.value).toBe("Exampleamide 50 mg tablet");
  expect(item.dosage_form.value).toBe("film-coated tablet");
  for (const f of ["strength", "release"]) await expect(list.getByTestId(`start-field-products[${before}].${f}`)).toBeVisible();
});
