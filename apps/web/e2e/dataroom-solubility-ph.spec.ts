// The reference solubility's pH on the Data room's PK-Sim inputs (T26: T3-M1, T3-M2), on the made-up Exampleamide's
// delivery (software test data, never client data): once a person enters the reference solubility, its Reference pH row
// stays and asks for the pH; the pH is entered on the row itself, unblocks the send's "no pH", and can be withdrawn again
// (audited as the person's, with a reason picked, nothing typed).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");

function fixture(...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", FIXTURE, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

test("an entered solubility keeps its pH row, the pH is entered there and withdrawn again", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 100 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  const api = `/api/v1/projects/${projectId}/dataroom`;
  const zip = fixture("zip", mkdtempSync(join(tmpdir(), "dataroom-"))).zip as string;
  const up = await request.post(`${api}/uploads`, { headers: AUTH, multipart: {
    files: { name: "Exampleamide delivery.zip", mimeType: "application/zip", buffer: readFileSync(zip) } } });
  expect(up.ok(), await up.text()).toBeTruthy();
  expect((await request.post(`${api}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`${api}/run`, { headers: AUTH })).json()).data.state,
                    { timeout: 120_000 }).toBe("done");
  fixture("seed", join(process.env.E2E_DATA_DIR!, "read-root"), projectId);
  // the solubility entered by a person, as project a of the T3 walkthrough did
  const entered = await request.post(`${api}/entered`, { headers: AUTH, data: {
    key: "phys.solubility.ref", label: "Solubility at reference pH", value: 300, unit: "mg/ml", reason: "Agreed with the client" } });
  expect(entered.ok(), await entered.text()).toBeTruthy();

  await page.goto(`/projects/${projectId}/dataroom`);
  await page.getByTestId("rail-scenarios").click();
  const ph = page.getByTestId("input-phys.solubility.ref_ph");
  await expect(ph).toContainText("Reference pH");
  await expect(page.getByTestId("publish-blocked")).toContainText("the reference solubility has no pH");

  await ph.getByTestId("enter-open-phys.solubility.ref_ph").click();
  const form = page.getByTestId("enter-phys.solubility.ref_ph");
  await form.getByTestId("enter-value").fill("1.2");
  // UX-16: the disabled buttons say what they wait for (the send: what blocks it, before why now)
  await expect(form.getByRole("button", { name: "Enter" })).toHaveAccessibleDescription("Pick where it comes from first");
  await expect(page.getByTestId("publish-send")).toHaveAccessibleDescription("Settle what still keeps it from being sent first");
  await form.getByTestId("enter-reason-1").click();                     // "Agreed with the client"
  await form.getByRole("button", { name: "Enter" }).click();
  await expect(ph).toContainText("1.2");
  await expect(ph.getByTestId("withdraw-open-phys.solubility.ref_ph")).toBeVisible();
  await expect(page.getByTestId("publish-blocked")).not.toContainText("has no pH");
  await page.screenshot({ path: test.info().outputPath("dataroom-solubility-ph.png"), fullPage: true });

  await ph.getByTestId("withdraw-open-phys.solubility.ref_ph").click();
  await page.getByTestId("withdraw-phys.solubility.ref_ph").getByTestId("withdraw-reason-0").click();   // "Entered by mistake"
  await expect(ph.getByTestId("enter-open-phys.solubility.ref_ph")).toBeVisible();
  await expect(page.getByTestId("publish-blocked")).toContainText("the reference solubility has no pH");
});
