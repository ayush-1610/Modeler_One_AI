// A client's own file as the source of a value typed on Inputs (T34, T3-S14): a client report has no DOI or URL, so it
// is cited by its file in the project (its stored document, name and id, and the page) with the sentence copied from
// that page, which the API checks word for word. Software test data (the made-up Exampleamide), never a model.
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
