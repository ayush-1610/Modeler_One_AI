// One readiness strip (UX-12; H1 plan task 9, C02, R09): what an unfinished earlier step still needs is said once per page,
// the same way on Inputs, Review & sign and Run: its count, the first three items (each keeping its link where it has one)
// and a "Show all n" that opens the rest; never a second paragraph banner that lists the same blockers again. On the
// Exampleamide delivery (software test data, `fixtures/dataroom.py`), its Start left unfinished, at 1440 and 390 px.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";

import { AUTH } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");

const PROPOSAL = `Technical proposal: PBPK modelling support for Exampleamide Tablets

1. Objective
The objective of this work is to develop and verify a PBPK model of exampleamide.

2. The drug
Exampleamide is a BCS Class I compound.
It is metabolized mainly by CYP3A4, and about 30% of a dose is excreted unchanged in urine.
`;

function fixture(...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", FIXTURE, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

/** A project whose proposal code has read (agents off), the Exampleamide delivery read and seeded in its room, Start not
 *  finished (the drafts wait on a person). */
async function delivered(request: APIRequestContext): Promise<string> {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "true",
    files: { name: "Technical proposal.md", mimeType: "text/markdown", buffer: Buffer.from(PROPOSAL) } } });
  expect(made.ok(), await made.text()).toBeTruthy();
  const id = (await made.json()).data.project_id as string;
  await expect.poll(async () => (await (await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH })).json())
    .data.extraction_running, { timeout: 60_000 }).toBe(false);
  const api = `/api/v1/projects/${id}/dataroom`;
  const zip = fixture("zip", mkdtempSync(join(tmpdir(), "dataroom-"))).zip as string;
  const up = await request.post(`${api}/uploads`, { headers: AUTH, multipart: {
    files: { name: "Exampleamide delivery.zip", mimeType: "application/zip", buffer: readFileSync(zip) } } });
  expect(up.ok(), await up.text()).toBeTruthy();
  expect((await request.post(`${api}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`${api}/run`, { headers: AUTH })).json()).data.state,
                    { timeout: 120_000 }).toBe("done");
  fixture("seed", join(process.env.E2E_DATA_DIR!, "read-root"), id);
  return id;
}

async function startReasons(request: APIRequestContext, id: string): Promise<string[]> {
  const steps = (await (await request.get(`/api/v1/projects/${id}/steps`, { headers: AUTH })).json()).data.steps as
    { step: string; state: string; reasons: string[] }[];
  const start = steps.find((s) => s.step === "start")!;
  expect(start.state, "the fixture leaves Start unfinished").not.toBe("done");
  return start.reasons;
}

/** The page's one readiness strip: its count, the first three items, "Show all n" opening the rest, and the way there. */
async function oneStrip(page: Page, n: number): Promise<Locator> {
  const strips = page.locator("[data-readiness-strip]");
  await expect(strips).toHaveCount(1);
  const strip = strips.first();
  await expect(strip).toBeVisible();
  await expect(strip).toHaveAttribute("data-count", String(n));
  await expect(strip.getByTestId("step-blocked-count")).toHaveText(`Start is not finished: ${n} things still need you there.`);
  await expect(strip.getByTestId("step-blocked-first").locator("> li")).toHaveCount(3);
  const more = strip.getByTestId("step-blocked-more");
  await expect(more.locator("summary")).toHaveText(`Show all ${n}`);
  await expect(more.locator("li").first()).toBeHidden();             // closed until asked
  await more.locator("summary").click();
  await expect(more.locator("li")).toHaveCount(n - 3);
  await expect(more.locator("li").last()).toBeVisible();
  // Start is the Data room's question section now (T18c; UX-03 ST-37): the way there says so
  await expect(strip.getByTestId("step-blocked-go")).toHaveText("Go to the question");
  await expect(strip.getByTestId("step-blocked-go")).toHaveAttribute("href", /\/dataroom\?section=question$/);
  return strip;
}

/** No other paragraph or banner on the page says Start's blockers again: the last one is only in the strip. */
async function saidOnce(page: Page, reasons: string[]) {
  const last = reasons[reasons.length - 1];
  await expect(page.locator(".banner", { hasText: last })).toHaveCount(0);
  await expect(page.locator("p", { hasText: last })).toHaveCount(0);
  await expect(page.getByTestId("step-waiting").filter({ hasText: last })).toHaveCount(0);   // "Waiting on you" says this step's own
}

for (const width of [1440, 390]) {
  test(`one readiness strip, the same count on Review & sign, Run and Inputs (${width} px)`, async ({ page, request }) => {
    test.setTimeout(5 * 60_000);
    await page.setViewportSize({ width, height: width > 600 ? 1000 : 844 });
    const id = await delivered(request);
    const reasons = await startReasons(request, id);
    const n = reasons.length;
    expect(n, "the strip folds more than three items").toBeGreaterThan(3);

    // Review & sign: the plan is made from ready inputs, so the page says what Start still needs
    await page.goto(`/projects/${id}/plan`);
    const review = await oneStrip(page, n);
    await expect(review).toHaveAttribute("data-testid", "plan-blocked");
    await saidOnce(page, reasons);
    await page.locator("[data-readiness-strip] summary").click();     // closed again for the screenshot
    await page.screenshot({ path: test.info().outputPath(`ux12-review-${width}.jpg`), quality: 70, fullPage: true });

    // Run: the same strip, the same count
    await page.goto(`/projects/${id}/campaigns`);
    const run = await oneStrip(page, n);
    await expect(run).toHaveAttribute("data-testid", "run-blocked");
    await saidOnce(page, reasons);
    await page.locator("[data-readiness-strip] summary").click();
    await page.screenshot({ path: test.info().outputPath(`ux12-run-${width}.jpg`), quality: 70, fullPage: true });

    // Inputs (opened on an area the room does not take over): Start's blockers are said once, with the same count, in the
    // banner the one-way-in keeps (D4, UX-03 IN-05: "Nothing is sent to the model until it is")
    await page.goto(`/projects/${id}/inputs?tab=compound`);
    await expect(page.getByTestId("tab-compound")).toHaveAttribute("aria-selected", "true");   // the workspace has read the page
    const banner = page.getByTestId("inputs-start-not-done");
    await expect(banner).toHaveCount(1);
    await expect(banner).toContainText(`Start is not finished (${n} left)`);
    await expect(banner).toContainText("Nothing is sent to the model until it is");
    await expect(page.locator(".banner", { hasText: reasons[0] })).toHaveCount(1);
    await expect(page.getByTestId("step-waiting").filter({ hasText: reasons[0] })).toHaveCount(0);
    await page.screenshot({ path: test.info().outputPath(`ux12-inputs-${width}.jpg`), quality: 70, fullPage: true });
  });
}

// Inputs' banner is drawn by `app/projects/[projectId]/inputs/page.tsx`, which UX-09 holds while this lands: once it is free,
// the banner becomes the same strip (`<StepBlocked step="inputs" testId="inputs-start-not-done" …>`, keeping IN-05's words),
// and this test runs.
test.fixme("Inputs shows the same strip, not a paragraph banner listing Start's blockers", async ({ page, request }) => {
  const id = await delivered(request);
  const reasons = await startReasons(request, id);
  await page.goto(`/projects/${id}/inputs?tab=compound`);
  const strip = await oneStrip(page, reasons.length);
  await expect(strip).toHaveAttribute("data-testid", "inputs-start-not-done");
  await expect(strip).toContainText("Nothing is sent to the model until it is");
  await saidOnce(page, reasons);
});
