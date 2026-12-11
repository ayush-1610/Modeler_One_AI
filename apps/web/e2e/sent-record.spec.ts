// T92 (owner, 2026-12-11, option (a)): the Data room's "Sent to PK-Sim" record, opened at its own address
// (`/dataroom?section=sent`), holds Inputs' after-send parts as they are. Its summary says "Not sent yet" before the room's
// first send and who sent what, when, signed, after it; every area of Inputs opens in it and the address keeps the room's
// section; the pre-send duplicates the room holds are one line pointing there; the release-model confirmation is a
// correction after the send; "Reveal for this check" is audited (D-15) and the masks stay; Confirm and sign goes through
// the step-up (Part 11) after the spot check; a person who may not change the project sees the record with its write
// controls held (disabled, UX-09). Software test data (the made-up Exampleamide and Blindamide), never a model.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, type Locator, type Page, test } from "@playwright/test";

import { areaQuery } from "../lib/inputsWork";
import { AUTH, finishStart, projectWithInputs } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const ROOM_FIXTURE = join(__dirname, "fixtures", "dataroom.py");
const NAME = "Exampleamide_100_mg_reformulated";
const SHOTS = process.env.E2E_SHOTS_DIR;

function fixture(script: string, ...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", script, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

async function shot(page: Page, name: string) {
  await page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
  if (SHOTS) await page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: true });
}

/** The members read of a project shared with this person to read, its owner Ana (the API's own answer for a member). */
async function sharedToRead(page: Page) {
  await page.route("**/api/v1/projects/*/members", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, data: { ...real.data, managed: true, owner: "ana", owner_name: "Ana", you_change_it: false } } });
  });
}

const record = (projectId: string, query = "") => `/projects/${projectId}/dataroom?section=sent${query ? `&${query}` : ""}`;

test.describe("areaQuery (pure)", () => {
  test("on Inputs' own page an area's address is its own", () => {
    expect(areaQuery("page", "tab=todo&only=1", "tab=compound")).toBe("tab=compound");
  });
  test("in the room's record the room's section is kept and the workspace's parameters replaced", () => {
    expect(areaQuery("room", "section=sent&tab=todo&status=missing&at=step-waiting", "tab=compound")).toBe("section=sent&tab=compound");
    expect(areaQuery("room", "section=sent", "tab=todo&only=1&status=to_confirm")).toBe("section=sent&tab=todo&only=1&status=to_confirm");
    expect(areaQuery("room", "", "tab=files")).toBe("section=sent&tab=files");
    expect(areaQuery("room", "section=sent&release=Test&digitize=abc&page=2&study=x", "tab=studies")).toBe("section=sent&tab=studies");
  });
});

test.use({ viewport: { width: 1600, height: 1200 } });

test("the record says not sent, then who sent what; every area opens in it; a release model is corrected after the send", async ({ page, request }) => {
  test.setTimeout(6 * 60_000);
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 100 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  const api = `/api/v1/projects/${projectId}`;
  const room = `${api}/dataroom`;
  // the room read, the agents' answers seeded, the question confirmed, every room decision taken as suggested, Start
  // finished, the two values settled (as release-model.spec.ts brings the room to its send)
  const zip = fixture(ROOM_FIXTURE, "zip", mkdtempSync(join(tmpdir(), "dataroom-"))).zip as string;
  expect((await request.post(`${room}/uploads`, { headers: AUTH, multipart: {
    files: { name: "Exampleamide delivery.zip", mimeType: "application/zip", buffer: readFileSync(zip) } } })).ok()).toBeTruthy();
  expect((await request.post(`${room}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`${room}/run`, { headers: AUTH })).json()).data.state,
                    { timeout: 120_000 }).toBe("done");
  fixture(ROOM_FIXTURE, "seed", join(process.env.E2E_DATA_DIR!, "read-root"), projectId);
  const view = (await (await request.get(room, { headers: AUTH })).json()).data;
  expect((await request.put(`${room}/question`, { headers: AUTH, data: { card: view.question, confirmed: true } })).ok()).toBeTruthy();
  for (const d of (view.decisions as { id: string; suggested: string; on_inputs: boolean }[]).filter((x) => !x.on_inputs)) {
    expect((await request.post(`${room}/decisions/${encodeURIComponent(d.id)}`, { headers: AUTH,
      data: { chosen: d.suggested, reason: "as suggested" } })).ok()).toBeTruthy();
  }
  const fields = (await (await request.get(`${api}/brief`, { headers: AUTH })).json()).data.brief.fields as Record<string, { status: string }>;
  const scenarios = [0, 1].flatMap((i) => ["route", "food_state", "dose"].map((k) => `scenarios[${i}].${k}`));
  const drafted = [...Object.entries(fields).filter(([, f]) => f.status === "DRAFTED").map(([path]) => path), ...scenarios]
    .map((path) => ({ path, status: "CONFIRMED" }));
  expect((await request.put(`${api}/brief`, { headers: AUTH, data: { changes: drafted } })).ok()).toBeTruthy();
  await finishStart(request, projectId);
  const needs = (await (await request.get(room, { headers: AUTH })).json()).data.needs_you as
    { kind: string; decision: string; path: string; seen: string; takes: string[]; values: { side: string; value: string }[] }[];
  for (const item of needs.filter((n) => n.kind === "two_values")) {
    const take = item.takes.includes("room") ? "room" : "start";
    expect((await request.post(`${room}/settle`, { headers: AUTH, data: {
      decision: item.decision, path: item.path, seen: item.seen, take, value: item.values.find((v) => v.side === take)?.value ?? "" } })).ok()).toBeTruthy();
  }

  // --- before the send: "Not sent yet", and Inputs' workspace below it, with no page head of its own ---
  await page.goto(record(projectId));
  const summary = page.getByTestId("sent-summary");
  await expect(summary).toHaveAttribute("data-sent", "no");
  await expect(summary).toContainText("Not sent yet");
  await expect(summary.getByTestId("sent-summary-line")).toHaveText(
    "Nothing has gone to PK-Sim. What is entered or confirmed below is used when the Data room's data is sent.");
  const workspace = page.getByTestId("record-workspace");
  await expect(workspace.getByTestId("area-bar")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Data room");              // the room's head, not Inputs'
  await expect(page.getByText("Step 2 of 4", { exact: false })).toHaveCount(0);
  await shot(page, "record-not-sent");

  // --- every area of Inputs opens in the record, nothing left out (the owner, 2026-12-11), and the address keeps the
  // room's section ---
  for (const area of ["todo", "compound", "formulations", "studies", "individuals", "settings", "files"]) {
    await page.getByTestId(`tab-${area}`).click();
    await expect(page.locator(`#inputs-tab-${area}`)).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/dataroom\\?section=sent&tab=${area}$`));
    await shot(page, `record-area-${area}`);
  }
  await page.getByTestId("tab-formulations").click();
  await expect(page.getByTestId("inputs-products")).toBeVisible();                       // the proposal's products
  await page.getByTestId("tab-todo").click();
  await expect(page.getByTestId("todo-group-ask")).toBeVisible();                        // Ask the client
  await expect(page.getByTestId("todo-group-checks")).toBeVisible();                     // Model checks
  await expect(page.getByTestId("selection-rule")).toContainText("The rules that choose between sources");
  // To do's status filter is written into the room's address too
  await page.getByTestId("to-confirm").click();
  await expect(page).toHaveURL(new RegExp(`\\?section=sent&tab=todo&status=to_confirm$`));
  await page.getByTestId("to-confirm").click();
  // an old address's area opens in the record (the redirect carries it: ?tab=)
  await page.goto(record(projectId, "tab=studies"));
  await expect(page.locator("#inputs-tab-studies")).toBeVisible();

  // --- the send (made in the room: one press, signed) ---
  const sent = await request.post(`${room}/publish`, { headers: AUTH, data: { reason: "sent for the record" } });
  expect(sent.ok(), await sent.text()).toBeTruthy();
  const wrote = (await sent.json()).data as { evidence: number; datasets: number; manifestation: string };
  await page.goto(record(projectId, "tab=formulations"));
  await expect(summary).toHaveAttribute("data-sent", "yes");
  await expect(summary).toContainText("Sent to PK-Sim");
  await expect(summary.getByTestId("sent-summary-line")).toContainText(
    new RegExp(`^Sent by Dev User at .+, signed: ${wrote.evidence} inputs? and ${wrote.datasets} observed datasets? written\\.$`));
  await expect(summary.getByTestId("sent-summary-signature")).toContainText(wrote.manifestation);
  await shot(page, "record-sent");

  // --- a correction after the send, in the record: the room's release-model proposal held for particle dissolution,
  // with a reason, then its particle inputs (the same component and API as on Inputs) ---
  const card = page.getByTestId("release-models").getByTestId(`proposal-${NAME}`);
  await expect(card).toHaveAttribute("data-state", "proposed");
  await card.getByTestId(`release-hold-open-${NAME}`).click();
  await card.getByTestId(`release-hold-reason-${NAME}`).fill("the plateau is the solubility limit in the medium");
  await card.getByTestId(`release-hold-${NAME}-confirm`).click();
  await expect(card).toHaveAttribute("data-state", "held");
  await expect(page).toHaveURL(new RegExp("section=sent"));
  await shot(page, "record-release-held");

  // --- a person who may not change the project: the record, every area, its write controls held (UX-09) ---
  await sharedToRead(page);
  await page.goto(record(projectId, "tab=formulations"));
  await expect(summary.getByTestId("sent-read-only")).toBeVisible();
  await expect(page.getByTestId("read-only-notice")).toBeVisible();                       // the room's one notice
  await expect(card).toHaveAttribute("data-state", "held");                               // the record is read
  await expect(page.getByTestId("inputs-add-data")).toBeDisabled();
  await expect(card.getByTestId(`particles-enter-${NAME}`)).toBeDisabled();
  await expect(card.getByTestId(`release-take-${NAME}`)).toBeDisabled();
  for (const area of ["todo", "compound", "studies", "individuals", "files"]) {
    await page.getByTestId(`tab-${area}`).click();
    await expect(page.locator(`#inputs-tab-${area}`)).toBeVisible();
  }
  await shot(page, "record-read-only");
});

test("Reveal for this check in the record is audited, and the D-15 masks stay; a reader sees it held", async ({ page, request }) => {
  const projectId = await projectWithInputs(request, "Blindamide", [
    { study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }, { study_id: "po-10", route: "oral", dose_mg: 10 },
    { study_id: "po-50", route: "oral", dose_mg: 50 }, { study_id: "po-100", route: "oral", dose_mg: 100 },
  ]);
  const api = `/api/v1/projects/${projectId}`;
  expect((await request.get(`${api}/plan`, { headers: AUTH })).ok()).toBeTruthy();           // the plan places the studies
  const on = await request.put(`${api}/blinding`, { headers: AUTH, data: { on: true, reason: "ICH M15 §4.1 for this project" } });
  expect(on.ok(), await on.text()).toBeTruthy();

  // a reader first: the withheld line and why, the reveal held (UX-09)
  await sharedToRead(page);
  await page.goto(record(projectId, "tab=studies"));
  const blinded = page.locator("[data-testid^='blinded-']").first();
  await expect(blinded).toContainText("Its values are blinded until the plan is signed (ICH M15), because the plan places it in S5 (external validation).");
  await expect(blinded.getByRole("button", { name: /Reveal for this check/ })).toBeDisabled();
  await expect(blinded.getByPlaceholder("why it must be seen now (required)")).toBeDisabled();
  await expect(blinded.locator("fieldset[data-read-only]")).toHaveCount(1);
  await page.unroute("**/api/v1/projects/*/members");

  // the owner: masked, then revealed for this check with a reason, recorded in the audit trail
  await page.goto(record(projectId, "tab=studies"));
  const testId = (await blinded.getAttribute("data-testid"))!;
  const card = page.getByTestId(testId.replace("blinded-", "dataset-"));
  await expect(card.locator(".series")).toHaveCount(0);
  await expect(card).not.toContainText("35");
  const link = blinded.getByRole("link", { name: /^the plan places it in S5 \(external validation\)/ });
  await expect(link).toHaveAttribute("href", `/projects/${projectId}/map#review-studies`);   // the MAP (T92)
  await shot(page, "record-blinded");
  await blinded.getByPlaceholder("why it must be seen now (required)").fill("check the transcription against the table");
  await blinded.getByRole("button", { name: "Reveal for this check" }).click();
  await expect(page.getByTestId(testId)).toHaveCount(0);
  await expect(card.locator(".series").first()).toBeVisible();
  await expect(card).toContainText("35");
  const events = (await (await request.get(`${api}/audit?limit=2000`, { headers: AUTH })).json()).data.events as
    { action: string; details?: Record<string, unknown> }[];
  const reveal = events.filter((e) => e.action === "dataset.reveal");
  expect(reveal).toHaveLength(1);
  expect(JSON.stringify(reveal[0])).toContain("check the transcription against the table");
  // shown again, the value is masked again: the reveal was for this check only
  await page.reload();
  await expect(page.getByTestId(testId)).toBeVisible();
  await expect(card.locator(".series")).toHaveCount(0);
});

test("in the record a study is spot-checked and confirmed and signed through the step-up", async ({ page, request }) => {
  test.setTimeout(6 * 60_000);
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 50 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  expect((await request.post(`/api/v1/projects/${projectId}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();
  const api = `/api/v1/projects/${projectId}`;
  const read = async <T,>(path: string) => (await (await request.get(`${api}/${path}`, { headers: AUTH })).json()).data as T;
  const dir = mkdtempSync(join(tmpdir(), "delivery-"));
  const made = fixture(join(__dirname, "fixtures", "delivery.py"), join(process.env.E2E_DATA_DIR!, "read-root"), projectId, dir) as
    { files: string[]; waiting: { mapping_id: string } };

  // the client's files added from the record's own "Add data", read by code (the Delivery path)
  await page.goto(record(projectId, "tab=studies"));
  await page.getByTestId("client-upload-studies").setInputFiles(made.files.map((name) => join(dir, name)));
  await page.getByTestId("tab-files").click();
  const section = page.getByTestId("delivery-section");
  await expect(section.getByTestId("delivery-total-files")).toHaveText("2", { timeout: 120_000 });
  await expect(section.getByTestId("delivery-running")).toHaveCount(0, { timeout: 120_000 });
  await expect(page).toHaveURL(/section=sent&tab=files/);
  await shot(page, "record-files");
  type Row = { subject: string; label: string };
  const delivery = await read<{ deliveries: { files: { file_id: string; name: string }[] }[]; subjects: Row[] }>("delivery");
  const study = delivery.subjects.find((s) => s.label === "230-23")!;
  const files = delivery.deliveries.flatMap((d) => d.files);
  const expand = async (toggle: Locator) => {
    await expect(toggle).toBeVisible();
    if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
  };

  // the delivery's clean-up, settled as on Inputs: the waiting layout approved, the stray note marked as not data
  await page.getByTestId("tab-studies").click();
  await expand(page.getByTestId(`delivery-subject-open-${study.subject}`));
  const card = page.getByTestId(`delivery-card-${study.subject}`);
  const before = await read<{ tables: { id: string; mapping_id: string | null }[] }>(`delivery/subjects/study/${study.subject}`);
  const urine = before.tables.find((t) => t.mapping_id === made.waiting.mapping_id)!;
  await card.getByTestId(`delivery-table-mapping-${urine.id}`).click();
  const mapping = page.getByTestId("delivery-mapping-dialog");
  await mapping.getByTestId("mapping-approve-why").fill("the urine table's layout, checked against the file");
  await mapping.getByTestId("mapping-approve-submit").click();
  await expect(mapping.getByTestId("mapping-status")).toHaveText("approved");
  await mapping.getByTestId("mapping-close").click();
  await expect(card.locator('[data-code="MAPPING_NOT_APPROVED"]')).toHaveCount(0, { timeout: 120_000 });
  const workbook = files.find((f) => !f.name.endsWith(".pdf"))!;
  await page.getByTestId("tab-todo").click();
  await page.getByTestId(`notread-mark-open-${workbook.file_id}`).click();
  await page.getByTestId(`notread-mark-${workbook.file_id}-why`).fill("a working note, not data");
  await page.getByTestId(`notread-mark-${workbook.file_id}-submit`).click();
  await expect(page.getByTestId(`notread-${workbook.file_id}`)).toHaveCount(0);
  await page.getByTestId("tab-studies").click();
  await expand(page.getByTestId(`delivery-subject-open-${study.subject}`));
  await expect(card.getByTestId(`delivery-gate-${study.subject}`)).toHaveCount(0);
  // the facts no file states, the required item asked of the client, the failed check accepted as is
  const facts = card.getByTestId(`delivery-facts-form-${study.subject}`);
  await card.getByTestId(`delivery-enter-gap-${study.subject}-route-value`).selectOption("oral");
  await facts.getByTestId(`delivery-facts-form-${study.subject}-why`).fill("from the protocol");
  await facts.getByTestId(`delivery-facts-form-${study.subject}-submit`).click();
  await expect(card.getByTestId(`delivery-gap-${study.subject}-route`)).toHaveCount(0);
  for (const [label, entered] of [["Number of subjects", "24"], ["Purpose of the study", "model_building"], ["Dosage form", "ir_tablet"]]) {
    const control = facts.locator(".facts-row", { hasText: label }).locator('[data-testid$="-value"]');
    if (await control.evaluate((e) => e.tagName) === "SELECT") await control.selectOption(entered);
    else await control.fill(entered);
  }
  await facts.getByTestId(`delivery-facts-form-${study.subject}-why`).fill("from the protocol");
  await facts.getByTestId(`delivery-facts-form-${study.subject}-submit`).click();
  await expect(facts).toHaveCount(0);
  await card.getByTestId(`delivery-dispose-${study.subject}-REQ-sys.demographics-choice`).selectOption("ask_client");
  await card.getByTestId(`delivery-dispose-${study.subject}-REQ-sys.demographics-why`).fill("asked in the data request");
  await card.getByTestId(`delivery-dispose-${study.subject}-REQ-sys.demographics-submit`).click();
  await expect(card.getByTestId(`delivery-requirement-${study.subject}-REQ-sys.demographics`)).toContainText("asked of the client");
  const above = card.locator('[data-code="ABOVE_RANGE"]');
  await above.locator('[data-testid^="delivery-override-open-"]').click();
  await above.locator('[data-testid$="-why"]').fill("read against the source: written as >1000");
  await above.locator('[data-testid$="-submit"]').click();
  await expect(card.getByTestId(`delivery-blocker-${study.subject}-CHECK_FAILED`)).toHaveCount(0);

  // --- the spot check, in the record: drawn, each value ticked against its source, recorded once ---
  await expect(card.getByTestId(`delivery-blocker-${study.subject}-SPOT_CHECK`)).toBeVisible();
  await card.getByTestId(`spot-draw-${study.subject}`).click();
  const ticks = card.locator('[data-testid^="spot-tick-"]');
  await expect(ticks.first()).toBeVisible();
  const wanted = await ticks.count();
  for (let i = 0; i < wanted; i += 1) await ticks.nth(i).check();
  await expect(card.getByTestId(`spot-progress-${study.subject}`)).toContainText(`${wanted} of ${wanted} ticked`);
  await shot(page, "record-spot-check");
  await card.getByTestId(`spot-submit-${study.subject}`).click();
  await expect(card.getByTestId(`spot-state-${study.subject}`)).toHaveText("complete");

  // --- Confirm and sign (Part 11): the API's step-up refusal opens the step-up; then signed with the token's step-up ---
  await card.getByTestId(`delivery-confirm-${study.subject}`).click();
  const dialog = page.getByTestId("delivery-confirm-dialog");
  await expect(dialog.getByTestId("delivery-confirm-rules")).toContainText("UNVERIFIED");
  await expect(dialog.getByTestId("delivery-confirm-blockers")).toHaveCount(0);
  await page.route("**/subjects/**:confirm", (route) => route.fulfill({
    status: 403, contentType: "application/json",
    body: JSON.stringify({ detail: { code: "STEP_UP_REQUIRED", message: "Confirm your identity to sign." } }),
  }));
  await dialog.getByTestId("delivery-confirm-sign").click();
  const stepUp = page.getByRole("dialog", { name: "Confirm your identity to sign" });
  await expect(stepUp).toBeVisible();
  await expect(page.locator('input[type="password"]')).toHaveCount(0);       // the step-up is Keycloak's: no password typed here
  await shot(page, "record-step-up");
  await page.keyboard.press("Escape");
  await expect(dialog.getByTestId("delivery-confirm-problem")).toContainText("Confirm your identity to sign.");
  await page.unroute("**/subjects/**:confirm");
  await dialog.getByTestId("delivery-confirm-sign").click();
  await expect(dialog.getByTestId("delivery-signed")).toContainText(/Dev User \| Reviewed \| \d{4}-\d\d-\d\d/);
  await shot(page, "record-signed");
  const signatures = (await read<{ signatures: { record_type: string }[] }>("signatures")).signatures ?? [];
  expect(signatures.filter((s) => s.record_type === "intake-confirmation")).toHaveLength(1);
});
