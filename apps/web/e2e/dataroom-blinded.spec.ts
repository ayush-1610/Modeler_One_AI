// T47: D-15 in the Data room, by the one rule Inputs follows. A study of the delivery is entered for external validation
// on its card (as inputs-blinded.spec.ts test 1), so the report that holds it is blinded; the same report then dropped in
// the Data room is withheld whole there too: its file, pages, parts and original are refused with why, its Files row
// says why, and no value of the blinded studies is in the room or the slot map. Software test data (the made-up
// Exampleamide), never a model.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const WHY = "CSR table 14.2.2: Cmax 35.6 ng/mL in 6 subjects, kept for external validation";

type Row = { subject: string; label: string; blinded: boolean };
type Doc = { name: string; sha256: string; blinded: boolean; blinded_by: string[] };
type RoomFile = { path: string; name: string; sha256: string; blinded: boolean; blinded_by: string[] };

test("a report blinded through the delivery is withheld whole in the Data room, and its Files row says why", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 50 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  expect((await request.post(`/api/v1/projects/${projectId}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();
  const api = `/api/v1/projects/${projectId}`;
  const read = async <T,>(path: string) => (await (await request.get(`${api}/${path}`, { headers: AUTH })).json()).data as T;

  // the delivery's workbook and report, read on Inputs with the layouts signed off earlier
  const dir = mkdtempSync(join(tmpdir(), "room-blinded-"));
  const printed = execFileSync("uv", ["run", "python", join(__dirname, "fixtures", "delivery.py"),
                                      join(process.env.E2E_DATA_DIR!, "read-root"), projectId, dir], { cwd: REPO }).toString();
  const fixture = JSON.parse(printed.trim().split("\n").pop()!) as { files: string[] };
  await page.goto(`/projects/${projectId}/inputs?tab=studies`);
  await page.getByTestId("tab-studies").click();
  await page.getByTestId("client-upload-studies").setInputFiles(fixture.files.map((name) => join(dir, name)));
  await page.getByTestId("tab-files").click();
  const section = page.getByTestId("delivery-section");
  await expect(section.getByTestId("delivery-total-files")).toHaveText("2", { timeout: 120_000 });
  await expect(section.getByTestId("delivery-running")).toHaveCount(0, { timeout: 120_000 });

  // blinding on; 231-24 and 230-25 entered for external validation on their cards
  const on = await request.put(`${api}/blinding`, { headers: AUTH, data: { on: true, reason: "external validation is blinded until the MAP is signed" } });
  expect(on.ok(), await on.text()).toBeTruthy();
  const subjects = (await read<{ subjects: Row[] }>("delivery")).subjects;
  for (const label of ["231-24", "230-25"]) {
    const s = subjects.find((x) => x.label === label)!;
    const entered = await request.post(`${api}/delivery/subjects/study/${s.subject}:enter`, { headers: AUTH,
      data: { field: "intended_use", value: "external_validation", why: WHY } });
    expect(entered.ok(), await entered.text()).toBeTruthy();
  }
  const pdf = fixture.files.find((n) => n.endsWith(".pdf"))!;
  const reportDoc = (await read<{ documents: Doc[] }>("documents")).documents.find((d) => d.name === pdf)!;
  expect(reportDoc.blinded_by).toEqual(["230-25"]);

  // --- the same files dropped in the Data room and read ---
  const room = `${api}/dataroom`;
  const up = await request.post(`${room}/uploads`, { headers: AUTH, multipart: {
    files: { name: pdf, mimeType: "application/pdf", buffer: readFileSync(join(dir, pdf)) } } });
  expect(up.ok(), await up.text()).toBeTruthy();
  expect((await request.post(`${room}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await read<{ state: string }>("dataroom/run")).state, { timeout: 120_000 }).toBe("done");

  // its file, pages, parts and original: refused, with why, and no bytes
  const file = (await read<{ files: RoomFile[] }>("dataroom")).files.find((f) => f.name === pdf)!;
  expect(file.sha256).toBe(reportDoc.sha256);
  expect(file.blinded).toBe(true);
  expect(file.blinded_by).toEqual(["230-25"]);
  for (const route of [`files/${file.sha256}`, `files/${file.sha256}/pages/1.png`, `files/${file.sha256}/parts/p1`]) {
    const got = await request.get(`${room}/${route}`, { headers: AUTH });
    expect(got.status(), route).toBe(409);
    const detail = (await got.json()).detail;
    expect(detail.code).toBe("BLINDED");
    expect(detail.blinded_by).toEqual(["230-25"]);
  }
  // no value of the blinded studies in the room (but the file list's why) or the slot map
  const whole = await read<Record<string, unknown>>("dataroom");
  const text = JSON.stringify({ ...whole, files: [] });
  for (const value of ["35.6", "0.5 ng/mL", "Table 5. Study 230-25"]) expect(text).not.toContain(value);
  expect(JSON.stringify(await read("slots"))).not.toMatch(/230-25|231-24/);

  // --- the page: the Files row says the file is withheld and why ---
  await page.goto(`/projects/${projectId}/dataroom?section=files`);
  const row = page.getByTestId(`file-row-${pdf}`);
  await expect(row.getByTestId("file-blinded")).toHaveText("Withheld");
  await expect(row.getByTestId("file-blinded-why")).toHaveText(
    "withheld until the MAP is signed (D-15): it holds the values of study 230-25");
  await expect(page.getByTestId("room-withheld-line")).toContainText("230-25");
  await page.screenshot({ path: test.info().outputPath("room-blinded-files.png"), fullPage: true });
});
