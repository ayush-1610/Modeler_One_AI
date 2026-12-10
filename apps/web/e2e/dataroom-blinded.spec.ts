// T47 / F-402: D-15 in the Data room (T18 audit §9.2.10). A report the delivery blinds on Inputs (as inputs-blinded.spec.ts
// test 1: blinding on, study 230-25 entered for external validation) and then dropped into the room is withheld there as
// on Inputs: its room file, pages and parts answer 409 BLINDED naming the study, and the room's Files row says why.
// Software test data (the made-up Exampleamide), never a model.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const WHY = "kept for external validation";

type Row = { subject: string; label: string; blinded: boolean };

test("a report the delivery blinds is refused in the Data room, and its Files row says why", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 50 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  expect((await request.post(`/api/v1/projects/${projectId}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();
  const api = `/api/v1/projects/${projectId}`;
  const read = async <T,>(path: string) => (await (await request.get(`${api}/${path}`, { headers: AUTH })).json()).data as T;

  // the delivery on Inputs: the workbook and the PDF report, read with the layouts signed off earlier
  const dir = mkdtempSync(join(tmpdir(), "room-blinded-"));
  const printed = execFileSync("uv", ["run", "python", join(__dirname, "fixtures", "delivery.py"),
                                      join(process.env.E2E_DATA_DIR!, "read-root"), projectId, dir], { cwd: REPO }).toString();
  const fixture = JSON.parse(printed.trim().split("\n").pop()!) as { files: string[] };
  const report = fixture.files.find((name) => name.endsWith(".pdf"))!;
  await page.goto(`/projects/${projectId}/inputs?tab=studies`);
  await page.getByTestId("tab-studies").click();
  await page.getByTestId("client-upload-studies").setInputFiles(fixture.files.map((name) => join(dir, name)));
  await page.getByTestId("tab-files").click();
  const section = page.getByTestId("delivery-section");
  await expect(section.getByTestId("delivery-total-files")).toHaveText("2", { timeout: 120_000 });
  await expect(section.getByTestId("delivery-running")).toHaveCount(0, { timeout: 120_000 });

  // the same report dropped into the Data room and read: served while nothing is blinded
  const bytes = readFileSync(join(dir, report));
  const up = await request.post(`${api}/dataroom/uploads`, { headers: AUTH,
    multipart: { files: { name: report, mimeType: "application/pdf", buffer: bytes } } });
  expect(up.status(), await up.text()).toBe(201);
  expect((await request.post(`${api}/dataroom/run`, { headers: AUTH, data: {} })).status()).toBe(202);
  await expect.poll(async () => (await read<{ state: string }>("dataroom/run")).state, { timeout: 120_000 }).toBe("done");
  const sha = (await read<{ files: { name: string; sha256: string }[] }>("dataroom")).files.find((f) => f.name === report)!.sha256;
  expect((await request.get(`${api}/dataroom/files/${sha}/pages/1.png`, { headers: AUTH })).status()).toBe(200);

  // blinding on; 230-25 (the report's table) entered for external validation: the delivery blinds the report
  const on = await request.put(`${api}/blinding`, { headers: AUTH, data: { on: true, reason: "external validation is blinded until the MAP is signed" } });
  expect(on.ok(), await on.text()).toBeTruthy();
  const study = (await read<{ subjects: Row[] }>("delivery")).subjects.find((s) => s.label === "230-25")!;
  const entered = await request.post(`${api}/delivery/subjects/study/${study.subject}:enter`, { headers: AUTH,
    data: { field: "intended_use", value: "external_validation", why: WHY } });
  expect(entered.ok(), await entered.text()).toBeTruthy();

  // the room follows on the next read: the file, its pages and its parts refused, naming the study
  for (const path of [`dataroom/files/${sha}`, `dataroom/files/${sha}/pages/1.png`, `dataroom/files/${sha}/parts/p1`]) {
    const got = await request.get(`${api}/${path}`, { headers: AUTH });
    expect(got.status(), path).toBe(409);
    const detail = (await got.json()).detail as { code: string; blinded_by: string[] };
    expect([detail.code, detail.blinded_by]).toEqual(["BLINDED", ["230-25"]]);
  }
  expect((await request.get(`${api}/documents/${sha}/raw`, { headers: AUTH })).status()).toBe(409);

  // the room's Files row says why
  await page.goto(`/projects/${projectId}/dataroom`);
  await page.getByTestId("rail-files").click();
  const row = page.getByTestId(`file-row-${report}`);
  await expect(row.getByTestId("file-blinded")).toHaveText("Blinded");
  await row.getByRole("button").first().click();
  await expect(page.getByTestId("file-blinded-why")).toContainText("Holds the values of 230-25, blinded until the MAP is signed: not opened");
  await expect(page.getByTestId("files-withheld")).toContainText("Study 230-25: its values are withheld");
});
