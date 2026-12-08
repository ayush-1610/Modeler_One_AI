// A client's own file as the source of a value typed on Inputs (T34, T3-S14): a client report has no DOI or URL, so it
// is cited by its file in the project (its stored document, name and id, and the page) with the sentence copied from
// that page, which the API checks word for word. Software test data (the made-up Exampleamide), never a model.
import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPORT = "# Study report 12\n\nThe intestinal permeability measured in Caco-2 cells was 1.5e-5 cm/s at pH 6.5.\n";

test("a client report with no DOI or URL is cited by its file in the project, and the value saves", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 50 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  expect((await request.post(`/api/v1/projects/${projectId}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();
  const stored = await request.post(`/api/v1/projects/${projectId}/documents`, { headers: AUTH, multipart: {
    role: "client_file", read: "false", files: { name: "study-report-12.md", mimeType: "text/markdown", buffer: Buffer.from(REPORT) } } });
  expect(stored.ok()).toBeTruthy();
  const doc = (await stored.json()).data.documents.find((d: { name: string }) => d.name === "study-report-12.md");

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

  const evidence = async () => (await (await request.get(`/api/v1/projects/${projectId}/evidence`, { headers: AUTH })).json()).data
    .evidence as { target: string; source_type: string; source: { doc_sha256: string | null; page: number | null; doi: string | null;
      url: string | null; title: string } }[];
  await expect.poll(async () => (await evidence()).filter((e) => e.target === "perm.intestinal")
    .map((e) => [e.source_type, e.source.doc_sha256, e.source.page, e.source.doi, e.source.url, e.source.title]))
    .toEqual([["CLIENT_REPORT", doc.sha256, 1, null, null, "study-report-12.md"]]);
  await expect(page.getByTestId("calculated-perm.intestinal")).toHaveCount(0);
});
