// The review queue (task T17): each slot the slot agents filled shows the verifier's outcome; accepting the molecular
// weight's candidate stores it in the model inputs as the person's, and picking the second of two stores that one.
// Accept says it records no reason, and no keyboard shortcut accepts any option (UX-11, audit R24).
// Software test data (a made-up compound), a scripted public source, no LLM.
import { execFileSync } from "node:child_process";
import { join, resolve } from "node:path";

import { expect, type APIRequestContext, type Page, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const MW = "compound.molecular_weight";

async function seeded(page: Page, request: APIRequestContext): Promise<string> {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 100 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  execFileSync("uv", ["run", "python", resolve(__dirname, "fixtures/slots_review.py"), join(process.env.E2E_DATA_DIR!, "read-root"), projectId], { cwd: REPO });
  await page.goto(`/projects/${projectId}/dataroom?section=slots`);
  await expect(page.getByTestId(`slot-outcome-${MW}`)).toHaveAttribute("data-status", "differs");
  await expect(page.getByTestId(`slot-option-${MW}-file`)).toContainText("300 g/mol");
  await expect(page.getByTestId(`slot-option-${MW}-public-1`)).toContainText("310.4 g/mol");
  await expect(page.getByTestId(`slot-option-${MW}-public-1`)).toContainText("Public record 999");
  return projectId;
}

test("accepting the molecular weight's candidate stores it as the person's", async ({ page, request }) => {
  await seeded(page, request);
  await page.getByTestId(`slot-option-${MW}-file-accept`).click();
  await expect(page.getByTestId(`slot-chosen-${MW}`)).toContainText(/Chosen by .+: 300 g\/mol \(csr\.pdf, 3\)/);
  await expect(page.getByTestId(`slot-${MW}`)).toContainText("300 g/mol");
  await page.screenshot({ path: test.info().outputPath("slot-review-accept.png"), fullPage: true });
});

test("Accept says it records no reason, and no key accepts any option (UX-11, R24)", async ({ page, request }) => {
  await seeded(page, request);
  const accept = page.getByTestId(`slot-option-${MW}-file-accept`);
  await expect(accept).toHaveAccessibleName("Accept");
  await expect(accept).toHaveAccessibleDescription("accepts the suggested value; no reason is recorded");
  const pick = page.getByTestId(`slot-option-${MW}-public-1-pick`);
  await expect(pick).toHaveAccessibleDescription("");                     // picking the other asks for a reason
  // No keyboard shortcut: keys pressed away from the buttons choose nothing.
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  for (const key of ["Enter", " ", "a", "A", "y", "1", "2", "Control+Enter", "Meta+Enter"]) await page.keyboard.press(key);
  await expect(page.getByTestId(`slot-chosen-${MW}`)).toHaveCount(0);
  await expect(accept).toBeVisible();
  await page.getByTestId(`slot-review-${MW}`).locator("xpath=ancestor::tr[1]").screenshot({ path: test.info().outputPath("slot-review-accept-says.png") });
});

test("picking the second of two stores that one", async ({ page, request }) => {
  await seeded(page, request);
  await page.getByTestId(`slot-option-${MW}-public-1-pick`).click();
  await page.getByTestId(`slot-option-${MW}-public-1-reason-0`).click();
  await expect(page.getByTestId(`slot-chosen-${MW}`)).toContainText("310.4 g/mol (Public record 999)");
  await expect(page.getByTestId(`slot-${MW}`)).toContainText("310.4 g/mol");
});
