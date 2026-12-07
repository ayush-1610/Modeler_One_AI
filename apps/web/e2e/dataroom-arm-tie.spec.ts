// An arm nothing ties to a product, tied on the Data room's page (T28: T3-M4), on the made-up Exampleamide's delivery
// (software test data, never client data): arm B's fact is left as one word of its line ("Treatments"), naming none of the card's products,
// their site or their role; the room asks which product it is with no suggestion, and the person's choice, with no
// reason to give, ties it and takes it off the send's waiting list.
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

test("an arm no file ties to a product is tied on the page, as the person chooses", async ({ page, request }) => {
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
  const root = join(process.env.E2E_DATA_DIR!, "read-root");
  fixture("seed", root, projectId);
  fixture("untie", root, projectId, "B");

  await page.goto(`/projects/${projectId}/dataroom`);
  await page.getByTestId("rail-design").click();
  const tie = page.getByTestId("decision-arm-product:EX-01:B");
  await expect(tie).toContainText("No file ties arm B of EX-01");
  await expect(tie.getByTestId("decision-suggestion")).toContainText("No suggestion");
  await expect(tie.getByTestId("decision-accept")).toHaveCount(0);                // nothing proposed to accept
  await expect(tie.getByTestId("decision-choose")).toBeDisabled();
  await tie.getByTestId("option-Exampleamide 100 mg").click();
  await expect(tie.locator("input[type=text], textarea")).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("dataroom-arm-tie-open.png"), fullPage: true });
  await tie.getByTestId("decision-choose").click();
  await expect(tie.getByTestId("decision-made")).toContainText("Exampleamide 100 mg");

  await page.getByTestId("rail-scenarios").click();
  await expect(page.getByTestId("publish-blocked")).not.toContainText("Arm B of EX-01");
  await expect(page.getByTestId("publish-blocked")).not.toContainText("arm B: its product is not known");
  await page.screenshot({ path: test.info().outputPath("dataroom-arm-tie.png"), fullPage: true });
});
