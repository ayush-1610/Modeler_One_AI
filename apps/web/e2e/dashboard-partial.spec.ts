// Home (earlier the dashboard) when part of what it reads cannot be read (seen on the server, 2026-11-08 and again 2026-11-24: "The
// campaigns could not be read (The API answered HTTP 500)"). It is the first page that reads every campaign at once, and
// one stored campaign in an earlier shape failed that whole read. Now a key this version does not know is left out, and a
// campaign that still does not read is named on the page with why; the rest of the list stands and is counted.
// The project's Overview names what it could not read too (UX-08, R07): the escalations and campaigns stored in a shape
// this version cannot read are counted, never dropped in silence. And a Data-room run whose cost could not be estimated
// asks "start anyway?" instead of starting.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH } from "./fixtures/inputs";

test("a campaign stored in an earlier shape no longer fails the list; one that cannot be read is named", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Partialine", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nPBPK model.") } } });
  const projectId = (await started.json()).data.project_id as string;

  const root = join(process.env.E2E_DATA_DIR!, "read-root", "dev");
  mkdirSync(root, { recursive: true });
  const file = join(root, "campaigns.json");
  const before = existsSync(file) ? readFileSync(file, "utf8") : null;
  // two escalations with no campaign and no stage: listed to everyone (no project to check) and unreadable
  const escFile = join(root, "escalations.json");
  const escBefore = existsSync(escFile) ? readFileSync(escFile, "utf8") : null;
  const escList = escBefore ? (JSON.parse(escBefore) as { escalations: unknown[] }).escalations : [];
  writeFileSync(escFile, JSON.stringify({ escalations: [...escList, { id: `esc-broken-1-${projectId}` }, { id: `esc-broken-2-${projectId}` }] }));
  const list = before ? (JSON.parse(before) as { campaigns: unknown[] }).campaigns : [];
  const legacyId = `camp-legacy-${projectId}`;
  const brokenId = `camp-broken-${projectId}`;
  const campaign = { project: projectId, compound: "Partialine", question: "q", modelRisk: "medium", budgetSeconds: 1,
                     elapsedSeconds: 0, currentStage: "S0", stages: [] };
  writeFileSync(file, JSON.stringify({ campaigns: [...list,
    // as an earlier version wrote it: a key today's record does not know (once a 500 for the whole list)
    { ...campaign, id: legacyId, status: "COMPLETED", legacyField: true },
    // a key today's record needs is missing: it cannot be shown, so it is named
    { ...campaign, id: brokenId }] }));
  try {
    const answer = await request.get("/api/v1/campaigns", { headers: AUTH });
    expect(answer.status()).toBe(200);
    const data = (await answer.json()).data as { campaigns: { id: string }[]; unreadable: { id: string }[] };
    expect(data.campaigns.map((c) => c.id)).toContain(legacyId);
    expect(data.unreadable.map((u) => u.id)).toEqual([brokenId]);
    await page.goto("/");
    await expect(page.getByTestId("home-projects").getByTestId(`project-row-${projectId}`)).toBeVisible();
    await expect(page.getByTestId("dash-partial")).toContainText(`One campaign was stored in a shape this version cannot read`);
    await expect(page.getByTestId("dash-partial")).toContainText(brokenId);
    await expect(page.getByTestId("dash-partial")).not.toContainText("The campaigns could not be read");
    await expect(page.getByTestId("kpi-running-now")).not.toContainText("could not be read");  // the rest is counted
    await expect(page.getByTestId("api-problem")).toHaveCount(0);                              // not a page-wide failure

    // the project's Overview counts the escalations and campaigns it cannot read (UX-08, R07)
    const escalations = await request.get("/api/v1/escalations", { headers: AUTH });
    const unreadable = ((await escalations.json()).data.unreadable ?? []) as { id: string }[];
    expect(unreadable.map((u) => u.id)).toEqual(expect.arrayContaining([`esc-broken-1-${projectId}`, `esc-broken-2-${projectId}`]));
    await page.goto(`/projects/${projectId}`);
    await expect(page.getByTestId("overview-escalations-unreadable")).toContainText(`${unreadable.length} escalations cannot be read`);
    await expect(page.getByTestId("overview-campaigns-unreadable")).toContainText("1 campaign cannot be read");
    await expect(page.getByTestId("overview-escalations-problem")).toHaveCount(0);           // the list itself was read
    await expect(page.getByTestId("archived-unknown")).toHaveCount(0);                       // and so was the project list
    await expect(page.getByTestId("overview-steps")).toBeVisible();
    await page.screenshot({ path: test.info().outputPath("overview-partial.png"), fullPage: true });
  } finally {
    if (before === null) writeFileSync(file, JSON.stringify({ campaigns: list })); else writeFileSync(file, before);
    if (escBefore === null) writeFileSync(escFile, JSON.stringify({ escalations: escList })); else writeFileSync(escFile, escBefore);
  }
});

test("a Data-room run whose cost could not be estimated asks before it starts", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Unpricedine", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nPBPK model.") } } });
  const projectId = (await started.json()).data.project_id as string;
  let runs = 0;
  // the estimate read fails; the run itself is only counted, never started
  await page.route("**/dataroom/run/estimate**", (route) => route.fulfill({ status: 500, contentType: "application/json",
    body: JSON.stringify({ data: null, meta: {}, errors: [{ code: "internal", message: "The estimate failed" }] }) }));
  await page.route("**/dataroom/run", (route) => {
    if (route.request().method() === "POST") runs += 1;
    return route.continue();
  });

  await page.goto(`/projects/${projectId}/dataroom`);
  // the drop zone answers once the page is live (hydrated): until it says the file was added, give it again
  await expect(async () => {
    await page.getByTestId("dataroom-upload").setInputFiles({ name: "label.md", mimeType: "text/markdown", buffer: Buffer.from("# Label\n100 mg tablet.") });
    await expect(page.getByTestId("intake-note")).toContainText("1 file added", { timeout: 3_000 });
  }).toPass();
  await page.getByTestId("dataroom-run").click();
  const ask = page.getByTestId("dr-run-estimate");
  await expect(ask).toHaveAttribute("data-gate", "ask-unknown");
  await expect(ask).toContainText("The cost could not be estimated: start anyway?");
  await expect(page.getByTestId("dataroom-run")).toBeDisabled();                 // asked once, not twice
  await page.screenshot({ path: test.info().outputPath("dataroom-unknown-cost.png"), fullPage: true });
  await page.getByTestId("dr-run-cancel").click();
  await expect(ask).toHaveCount(0);
  expect(runs).toBe(0);                                                           // nothing started without the answer
});
