// A conflict on a PK-Sim input settled on the Data room's page (T27: T3-M3), on the made-up Exampleamide's delivery
// (software test data, never client data): a second file states another basic pKa (9.5 beside the delivery's 8.9), so the
// pKa rows are a conflict that blocks the send; the row offers both values side by side, and the one a person picks,
// with a reason, is entered as their decision and unblocks the send.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");
const LAB = "Exampleamide pKa 9.5 (basic), potentiometric titration.";

function fixture(...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", FIXTURE, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

test("two sources that disagree on a pKa are picked between on the page, which unblocks the send", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 100 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  const api = `/api/v1/projects/${projectId}/dataroom`;
  const zip = fixture("zip", mkdtempSync(join(tmpdir(), "dataroom-"))).zip as string;
  for (const file of [{ name: "Exampleamide delivery.zip", mimeType: "application/zip", buffer: readFileSync(zip) },
                      { name: "pka-lab.txt", mimeType: "text/plain", buffer: Buffer.from(`${LAB}\n`) }]) {
    const up = await request.post(`${api}/uploads`, { headers: AUTH, multipart: { files: file } });
    expect(up.ok(), await up.text()).toBeTruthy();
  }
  expect((await request.post(`${api}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`${api}/run`, { headers: AUTH })).json()).data.state,
                    { timeout: 120_000 }).toBe("done");
  const root = join(process.env.E2E_DATA_DIR!, "read-root");
  fixture("seed", root, projectId);
  fixture("fact", root, projectId, "pka-lab.txt", "substance.pka", "9.5", LAB);

  await page.goto(`/projects/${projectId}/dataroom`);
  await page.getByTestId("rail-scenarios").click();
  const first = page.getByTestId("input-phys.pka.base.0");
  await expect(first).toContainText("8.9");
  await expect(page.getByTestId("input-phys.pka.base.1")).toContainText("9.5");
  await expect(page.getByTestId("publish-blocked")).toContainText("pKa (basic): the sources disagree");

  await first.getByTestId("pick-open-phys.pka.base.0").click();
  const pick = page.getByTestId("pick-phys.pka.base.0");
  await expect(pick.getByTestId("pick-side-0")).toContainText("8.9");
  await expect(pick.getByTestId("pick-side-1")).toContainText("9.5");
  await expect(pick.getByTestId("pick-use")).toBeDisabled();
  await pick.getByTestId("pick-side-1").click();
  await pick.getByTestId("pick-reason-0").click();                     // "The better method or the newer measurement"
  await page.screenshot({ path: test.info().outputPath("dataroom-pka-pick-open.png"), fullPage: true });
  await pick.getByTestId("pick-use").click();

  await expect(first).toContainText("9.5");
  await expect(first).toContainText("Entered");
  await expect(page.getByTestId("input-phys.pka.base.1")).toHaveCount(0);
  await expect(page.getByTestId("publish-blocked")).not.toContainText("pKa");
  await page.screenshot({ path: test.info().outputPath("dataroom-pka-pick.png"), fullPage: true });
});
