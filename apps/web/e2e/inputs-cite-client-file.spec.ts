// A client's own file as the source of a value typed on Inputs (T34, T3-S14): a client report has no DOI or URL, so it
// is cited by its file in the project (its stored document, name and id, and the page) with the sentence copied from
// that page, which the API checks word for word; the value's panel (UX-22) then names who accepted it and when. Software test data (the made-up Exampleamide), never a model.
import { type APIRequestContext, expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPORT = "# Study report 12\n\nThe intestinal permeability measured in Caco-2 cells was 1.5e-5 cm/s at pH 6.5.\n"
  + "The molecular weight is 263.4 g/mol, and its log P (octanol/water) is 2.3.\n";

type Doc = { id: string; name: string; sha256: string };
type Evidence = { target: string; source_type: string; source: { doc_sha256: string | null; page: number | null; doi: string | null;
  url: string | null; title: string } };

/** A project with its data checklist, and the client's report stored in its library. */
async function project(request: APIRequestContext): Promise<{ projectId: string; doc: Doc }> {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 50 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  expect((await request.post(`/api/v1/projects/${projectId}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();
  const stored = await request.post(`/api/v1/projects/${projectId}/documents`, { headers: AUTH, multipart: {
    role: "client_file", read: "false", files: { name: "study-report-12.md", mimeType: "text/markdown", buffer: Buffer.from(REPORT) } } });
  expect(stored.ok()).toBeTruthy();
  const doc = (await stored.json()).data.documents.find((d: Doc) => d.name === "study-report-12.md") as Doc;
  return { projectId, doc };
}

type Item = { id: string; target: string; state: string; decided_by: string | null; decided_at: string | null; conversion: string;
  grade_reason: string; grade_rubric: string };

async function items(request: APIRequestContext, projectId: string, target: string) {
  const all = (await (await request.get(`/api/v1/projects/${projectId}/evidence`, { headers: AUTH })).json()).data.evidence as Item[];
  return all.filter((e) => e.target === target);
}

async function evidence(request: APIRequestContext, projectId: string, target: string) {
  const items = (await (await request.get(`/api/v1/projects/${projectId}/evidence`, { headers: AUTH })).json()).data.evidence as Evidence[];
  return items.filter((e) => e.target === target)
    .map((e) => [e.source_type, e.source.doc_sha256, e.source.page, e.source.doi, e.source.url, e.source.title]);
}

test("a client report with no DOI or URL is cited by its file in the project, and the value saves", async ({ page, request }) => {
  const { projectId, doc } = await project(request);

  await page.goto(`/projects/${projectId}/inputs?tab=compound`);
  const perm = page.getByTestId("block-Permeability and absorption").getByTestId("record-perm.intestinal");
  await perm.getByTestId("add-open-perm.intestinal").click();
  const form = perm.getByTestId("add-perm.intestinal");
  await form.getByLabel("value for perm.intestinal").fill("1.5e-5");
  await form.getByLabel("unit for perm.intestinal").fill("cm/s");
  await form.getByLabel("source type for perm.intestinal").selectOption("CLIENT_REPORT");
  await expect(form.getByTestId("add-lacking-perm.intestinal")).toContainText("choose its file in the project");
  // the file is offered by its name and its id in the project's library
  await form.getByLabel("file for perm.intestinal").selectOption({ label: `study-report-12.md · ${doc.id}` });
  await expect(form.getByTestId("add-lacking-perm.intestinal")).toHaveText("Copy the sentence that states it from the file");
  await form.getByLabel("quote for perm.intestinal").fill("intestinal permeability measured in Caco-2 cells was 1.5e-5 cm/s");
  await page.screenshot({ path: test.info().outputPath("cite-client-file.png") });
  await form.getByRole("button", { name: "Add" }).click();

  await expect.poll(() => evidence(request, projectId, "perm.intestinal"))
    .toEqual([["CLIENT_REPORT", doc.sha256, 1, null, null, "study-report-12.md"]]);
  await expect(page.getByTestId("calculated-perm.intestinal")).toHaveCount(0);

  // --- the value panel (UX-22): a person accepts the value (the row already uses the client's value; its decision is
  // recorded here), and its panel names who accepted it and when, its file and page, its grade's reason and rubric and
  // its conversion; keyboard: Escape closes it and the focus returns to the value
  const [item] = await items(request, projectId, "perm.intestinal");
  const decided = await request.post(`/api/v1/projects/${projectId}/evidence/${item.id}:decide`, { headers: AUTH,
    data: { state: "ACCEPTED", reason: "the client's Caco-2 report" } });
  expect(decided.ok(), await decided.text()).toBeTruthy();
  await page.reload();
  const opener = perm.getByTestId("value-open-perm.intestinal");
  await expect(opener).toBeVisible();
  const [accepted] = await items(request, projectId, "perm.intestinal");
  expect(accepted).toMatchObject({ state: "ACCEPTED", decided_by: expect.any(String), decided_at: expect.any(String) });
  await opener.click();
  const panel = page.getByTestId("value-panel");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading", { level: 2 })).toBeFocused();
  await expect(panel.getByTestId("value-panel-decided")).toHaveText(
    new RegExp(`^Accepted by ${accepted.decided_by} on \\d{1,2} [A-Z][a-z]{2} \\d{4}, \\d\\d:\\d\\d UTC\\.$`));
  await expect(panel.getByTestId("value-panel-file")).toHaveText("study-report-12.md");
  await expect(panel.getByTestId("value-panel-page")).toHaveText("1");
  await expect(panel.getByTestId("value-panel-value")).toHaveText("0.000015 cm/s");
  await expect(panel.getByTestId("value-panel-conversion")).toHaveText(accepted.conversion || "none recorded");
  await expect(panel.getByTestId("value-panel-grade-reason")).toHaveText(accepted.grade_reason);
  await expect(panel.getByTestId("value-panel-grade-rubric")).toHaveText(`the evidence grading rubric, version ${accepted.grade_rubric}`);
  await expect(panel).not.toContainText("used by");
  await page.screenshot({ path: test.info().outputPath("value-panel.png") });
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  await expect(opener).toBeFocused();
  // opened from the keyboard and closed with its Close button: the focus returns to the value again
  await page.keyboard.press("Enter");
  await expect(panel).toBeVisible();
  await panel.getByTestId("side-panel-close").click();
  await expect(panel).toHaveCount(0);
  await expect(opener).toBeFocused();

  // at 390 px the panel fills the screen's width, inside it, and still names who accepted the value
  await page.setViewportSize({ width: 390, height: 844 });
  await opener.click();
  await expect(panel.getByTestId("value-panel-decided")).toContainText(`Accepted by ${accepted.decided_by}`);
  const box = (await panel.boundingBox())!;
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(390);
  expect(await panel.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  await page.screenshot({ path: test.info().outputPath("value-panel-390.png") });
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
});

test("To do's missing values cite one client file: each value's sentence is asked for, then every value saves", async ({ page, request }) => {
  const { projectId, doc } = await project(request);
  await page.goto(`/projects/${projectId}/inputs?tab=todo`);
  const mv = page.getByTestId("missing-values");
  await mv.getByTestId("mv-value-phys.mw").fill("263.4");
  await mv.getByTestId("mv-unit-phys.mw").fill("g/mol");
  await mv.getByTestId("mv-quote-phys.mw").fill("The molecular weight is 263.4 g/mol");
  await mv.getByTestId("mv-value-phys.logp").fill("2.3");
  await mv.getByTestId("mv-source").selectOption("CLIENT_REPORT");
  await mv.getByTestId("mv-submit").click();
  await expect(mv.getByRole("alert")).toHaveText("Give the source's DOI or URL, choose its file in the project, or call it an assumption");
  await expect(mv.getByTestId("mv-file")).toHaveAttribute("aria-invalid", "true");
  await mv.getByTestId("mv-file").selectOption({ label: `study-report-12.md · ${doc.id}` });
  await mv.getByTestId("mv-submit").click();
  await expect(mv.getByRole("alert")).toHaveText("Copy each value's sentence from the page of the file given");
  await expect(mv.getByTestId("mv-quote-phys.logp")).toHaveAttribute("aria-invalid", "true");
  await expect(mv.getByTestId("mv-quote-phys.mw")).not.toHaveAttribute("aria-invalid", "true");
  await mv.getByTestId("mv-quote-phys.logp").fill("its log P (octanol/water) is 2.3");
  await mv.getByTestId("mv-submit").click();
  await expect(page.getByTestId("todo-live")).toContainText("2 values added with “study-report-12.md”.");
  for (const target of ["phys.mw", "phys.logp"]) {
    expect(await evidence(request, projectId, target)).toEqual([["CLIENT_REPORT", doc.sha256, 1, null, null, "study-report-12.md"]]);
  }
});
