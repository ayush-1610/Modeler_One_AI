// The brief's question fields in the Data room (T18b-2; parity v2 S1b, S2b to S2d, S7a, S8, S12): each row is set in the
// room's question section, stands after a reload, and is held by the brief (the same API Start writes to, no second path).
// Agents are off, as in the other browser flows: code reads the proposal and drafts, each draft waits for a person.
// One state per field (UX-13, audit R12): an unset field shows one "not set" and one warning, not both.
import { execFileSync } from "node:child_process";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { AUTH } from "./fixtures/inputs";

const PROPOSAL = `Technical proposal: PBPK modelling support for Briefamide Tablets

1. Objective
The objective of this work is to develop and verify a PBPK model of briefamide and to evaluate, through virtual bioequivalence trials, whether the test formulation is bioequivalent to the reference product.

2. The drug
Briefamide is a BCS Class I compound.
It is metabolized mainly by CYP3A4, and about 30% of a dose is excreted unchanged in urine.
Its pharmacokinetics are linear and dose-proportional between 25 and 200 mg.
`;

async function room(request: APIRequestContext, page: Page, drug: string) {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: drug, extract: "true",
    files: { name: "Technical proposal.md", mimeType: "text/markdown", buffer: Buffer.from(PROPOSAL.replace(/[Bb]riefamide/g, (m) => m[0] + drug.slice(1))) } } });
  expect(made.ok(), await made.text()).toBeTruthy();
  const id = (await made.json()).data.project_id as string;
  await expect.poll(async () => (await (await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH })).json())
    .data.extraction_running, { timeout: 60_000 }).toBe(false);
  await page.goto(`/projects/${id}/dataroom?section=question`);
  await expect(page.getByTestId("brief-questions")).toBeVisible();
  return id;
}

type Rec = { value: unknown; status: string };
async function brief(request: APIRequestContext, id: string) {
  const got = await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH });
  return (await got.json()).data.brief as { fields: Record<string, Rec>; questions: { id: string; field: string; status: string }[] };
}

function ask(id: string, field: string, text: string) {
  execFileSync("uv", ["run", "python", join(__dirname, "fixtures", "agent_question.py"), join(process.env.E2E_DATA_DIR!, "read-root"),
                      id, field, text], { cwd: resolve(__dirname, "../../..") });
}

test("S1b: the PubChem CID and SMILES are set in the room", async ({ page, request }) => {
  const id = await room(request, page, "Identamide");
  await page.getByTestId("edit-drug.pubchem_cid").click();
  await page.getByTestId("input-drug.pubchem_cid").fill("2244");
  await page.getByTestId("save-drug.pubchem_cid").click();
  await page.getByTestId("edit-drug.smiles").click();
  await page.getByTestId("input-drug.smiles").fill("CC(=O)OC1=CC=CC=C1C(=O)O");
  await page.getByTestId("save-drug.smiles").click();
  await expect(page.getByTestId("start-field-drug.smiles")).toContainText("CC(=O)OC1=CC=CC=C1C(=O)O");
  await page.reload();
  await expect(page.getByTestId("start-field-drug.pubchem_cid")).toContainText("2244");
  const b = await brief(request, id);
  expect(String(b.fields["drug.pubchem_cid"].value)).toBe("2244");
  expect(b.fields["drug.smiles"].value).toBe("CC(=O)OC1=CC=CC=C1C(=O)O");
  await page.screenshot({ path: test.info().outputPath("brief-questions.png"), fullPage: true });
});

test("S2b and S2d: the BCS class is drafted with its source, confirmed in place, and can be changed", async ({ page, request }) => {
  const id = await room(request, page, "Bcsamide");
  const row = page.getByTestId("start-field-drug.bcs_class");
  await expect(row.locator(".chip", { hasText: "draft" })).toBeVisible();
  await row.getByTestId("confirm-drug.bcs_class").click();
  await expect(row.getByTestId("confirm-drug.bcs_class")).toHaveCount(0);
  expect((await brief(request, id)).fields["drug.bcs_class"].status).toBe("CONFIRMED");
  await row.getByTestId("edit-drug.bcs_class").click();
  await row.getByTestId("input-drug.bcs_class").selectOption({ index: 2 });
  await row.getByTestId("save-drug.bcs_class").click();
  await page.reload();
  expect((await brief(request, id)).fields["drug.bcs_class"].status).toBe("EDITED");
});

test("S2c: an open question is answered, or accepted as a limitation", async ({ page, request }) => {
  const id = await room(request, page, "Askedamide");
  ask(id, "drug.bcs_class", "Which BCS class does the label state?");
  ask(id, "drug.smiles", "Is the SMILES the free base?");
  await page.reload();
  const first = page.getByText("Which BCS class does the label state?");
  await expect(first).toBeVisible();
  const bcs = page.getByTestId("start-field-drug.bcs_class");
  await bcs.getByPlaceholder("The answer, or why it is acceptable").fill("Class I, per the proposal");
  await bcs.getByRole("button", { name: "Answer", exact: true }).click();
  await expect(first).toHaveCount(0);
  const smiles = page.getByTestId("start-field-drug.smiles");
  await smiles.getByPlaceholder("The answer, or why it is acceptable").fill("Not stated; accepted for now");
  await smiles.getByRole("button", { name: "Accept as a limitation" }).click();
  await expect(page.getByText("Is the SMILES the free base?")).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("Is the SMILES the free base?")).toHaveCount(0);
  const states = (await brief(request, id)).questions.map((q) => q.status).sort();
  expect(states).toContain("answered");
  expect(states).toContain("accepted_as_limitation");
});

test("S2c: an open question on a field the room shows nowhere else is listed and answerable", async ({ page, request }) => {
  const id = await room(request, page, "Otheramide");
  ask(id, "qoi.context_of_use", "Which regulator is the context of use for?");
  await page.reload();
  const other = page.getByTestId("brief-other-questions");
  await expect(other).toContainText("Which regulator is the context of use for?");
  await other.getByPlaceholder("The answer, or why it is acceptable").fill("Health Canada");
  await other.getByRole("button", { name: "Answer", exact: true }).click();
  await expect(page.getByTestId("brief-other-questions")).toHaveCount(0);
  expect((await brief(request, id)).questions.find((q) => q.field === "qoi.context_of_use")?.status).toBe("answered");
});

test("S7a: Read the proposal again redrafts and says so", async ({ page, request }) => {
  await room(request, page, "Readamide");
  await expect(page.getByTestId("brief-read")).toHaveText("Read the proposal again");
  await page.getByTestId("brief-read").click();
  await expect(page.getByTestId("brief-notice")).toContainText("read the proposal again");
});

test("S8: Confirm all N drafts keeps every draft as shown", async ({ page, request }) => {
  const id = await room(request, page, "Bulkamide");
  const all = page.getByTestId("brief-confirm-all");
  await expect(all).toContainText(/Confirm all \d+ drafts as shown/);
  await all.click();
  await expect(all).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId("brief-confirm-all")).toHaveCount(0);
  const b = await brief(request, id);
  expect(b.fields["drug.bcs_class"].status).toBe("CONFIRMED");
  expect(b.fields["qoi.text"].status).toBe("CONFIRMED");
});

test("S12: Send to the model is reachable from the Overview", async ({ page, request }) => {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Sendamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nPBPK modelling of Sendamide.") } } });
  const id = (await made.json()).data.project_id as string;
  await page.goto(`/projects/${id}/dataroom`);
  await expect(page.getByTestId("overview-send")).toBeVisible();
  await page.getByTestId("overview-send-go").click();
  await expect(page.getByTestId("publish")).toBeVisible();
});

// R12 (UX-13): one state per field. A row's "not set" and its warnings, counted in the row.
async function states(page: Page, path: string) {
  const row = page.getByTestId(`start-field-${path}`);
  const text = await row.innerText();
  return { notSet: (text.match(/not set/g) ?? []).length, warnings: await row.locator(".inline-issue, .start-question").count() };
}

test("R12 (UX-13): an unset field shows one \"not set\" and one warning, not both", async ({ page, request }) => {
  const id = await room(request, page, "Unsetamide");
  const path = "drug.smiles";
  const row = page.getByTestId(`start-field-${path}`);
  // nothing holds it up: "not set", no warning
  await expect(row.locator(".sb-missing")).toHaveText("not set");
  expect(await states(page, path)).toEqual({ notSet: 1, warnings: 0 });

  // Something holds it up: only the warning, which names what is missing. The room's own fields are not Start-required,
  // so the back end sends no such issue for them today; the brief's answer is changed in the browser (software test data)
  // to give the row the issue a required field gets ("<label>: not set yet", modeler_project/steps.py).
  await page.route(/\/api\/v1\/projects\/[^/]+\/brief(\?.*)?$/, async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const got = await route.fetch();
    const body = await got.json();
    const label = body.data.catalog.fields.find((f: { id: string }) => f.id === path).label as string;
    body.data.start.issues.push({ path, message: `${label}: not set yet` });
    await route.fulfill({ response: got, json: body });
  });
  await page.reload();
  await expect(row.locator(".inline-issue")).toContainText("not set yet");
  expect(await states(page, path)).toEqual({ notSet: 1, warnings: 1 });
  await expect(page.getByTestId(`unset-${path}`)).toHaveCount(0);
  await page.getByTestId("brief-drug").screenshot({ path: test.info().outputPath("ux13-field.png") });
  // the page polls the brief: wait for a read still inside the handler, or its late fulfill throws "already handled"
  await page.unrouteAll({ behavior: "wait" });

  // an agent's open question on the unset field (the back end's own): "not set", and the question is the one warning
  ask(id, path, "Is the SMILES the free base?");
  await page.reload();
  await expect(row.getByText("Is the SMILES the free base?")).toBeVisible();
  expect(await states(page, path)).toEqual({ notSet: 1, warnings: 1 });
});
