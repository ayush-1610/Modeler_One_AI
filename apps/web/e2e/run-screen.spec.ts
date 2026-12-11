// The Run screen (T92, Screen 3, `/projects/{id}/run`): the readiness line and "Start the campaign" (moved from the MAP's
// "Run the campaign": the same call, the signed MAP's staged inputs, owner only), this project's campaigns latest first,
// and the campaign itself through the monitor (`?campaign=`, the latest by default) with its tabs, the escalation banner,
// and every result surface labelled when the campaign is not a real PK-Sim run. Campaigns and escalations are seeded in
// the API's read root (software test data, no engine run); the plan read is answered by the test where a signed MAP is
// needed (the real signed path, from the delivery to the campaign, is dataroom-to-map.spec.ts).
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { dropEscalations } from "./fixtures/escalations";
import { AUTH } from "./fixtures/inputs";
import {
  campaignHref, evidenceOf, failureCause, latestFirst, runHref, startState, type PlanRead,
} from "../lib/run-plan";

// --- the pure logic (lib/run-plan.ts) -------------------------------------------------------------------------------

const MAP = {
  map_version: 2, version: 3, status: "APPROVED", stale_reasons: [],
  approvals: [{ printed_name: "Dr Ada Lead", by: "ada", at: "2026-12-11T09:30:00+00:00", meaning: "Approved" }],
  campaign: { compound: "Runamide", map_id: "map-p-v2", cpf_uri: "file:///p/cpf.json", cpf_sha256: "c".repeat(64),
              map_uri: "file:///p/map.json", observed_uri: "file:///p/observed.json", model_risk: "medium" },
};
const SIGNED: PlanRead = { signed: true, artifact: { status: "APPROVED", stale_reasons: [] }, map: MAP, deviations_pending: 0 };

test("a signed, current MAP with no campaign under way is ready to start, naming its version and signer", () => {
  const s = startState(SIGNED, null, null);
  expect(s.ready).toBe(true);
  expect(s.map).toEqual({ version: 2, signer: "Dr Ada Lead", at: "2026-12-11T09:30:00+00:00" });
  expect(s.body).toEqual(MAP.campaign);
});

test("the start waits, and says why: no MAP, inputs not ready, unsigned, deviations, out of date, a campaign under way", () => {
  expect(startState(null, "no model plan yet", null)).toMatchObject({ ready: false, waits: "map", why: expect.stringMatching(/No MAP yet/) });
  expect(startState(null, "the inputs are not ready: no CPF", null))
    .toMatchObject({ ready: false, waits: "map", why: expect.stringContaining("the inputs are not ready: no CPF") });
  expect(startState(null, null, null)).toMatchObject({ ready: false, waits: "loading" });
  expect(startState({ ...SIGNED, signed: false, map: null }, null, null))
    .toMatchObject({ ready: false, waits: "map", why: expect.stringMatching(/not signed/) });
  expect(startState({ ...SIGNED, deviations_pending: 2 }, null, null))
    .toMatchObject({ ready: false, waits: "map", why: expect.stringMatching(/2 deviations wait for the MIDD lead's signature/) });
  const stale = startState({ ...SIGNED, artifact: { status: "STALE", stale_reasons: ["CPF/main changed: v1 → v2"] } }, null, null);
  expect(stale).toMatchObject({ ready: false, waits: "map", why: expect.stringContaining("out of date (CPF/main changed: v1 → v2)") });
  expect(stale.map?.version).toBe(2);                                      // the signed version is still named
  const running = startState(SIGNED, null, { id: "camp_1", status: "RUNNING" });
  expect(running).toMatchObject({ ready: false, waits: "campaign", why: expect.stringContaining("camp_1 is running") });
  expect(startState(SIGNED, null, { id: "camp_2", status: "ESCALATED" }))
    .toMatchObject({ ready: false, waits: "campaign", why: expect.stringContaining("waits on a decision") });
  expect(startState({ ...SIGNED, map: { ...MAP, campaign: null } }, null, null)).toMatchObject({ ready: false, waits: "map" });
  // the campaigns unread: whether one runs is not known, and the API would start a second beside it
  expect(startState(SIGNED, null, "unknown"))
    .toMatchObject({ ready: false, waits: "campaign", why: expect.stringContaining("could not be read") });
});

test("what produced a campaign's numbers: PK-Sim, a fixture, an unidentified engine, or none recorded; and TEST ONLY data", () => {
  expect(evidenceOf({ engine: { kind: "pksim", command: "Rscript" } })).toEqual({ engine: "pksim", testOnly: [], label: null });
  expect(evidenceOf({ engine: { kind: "software-fixture", command: "stub" } }))
    .toMatchObject({ engine: "fixture", label: "software fixture, not a PK-Sim result" });
  expect(evidenceOf({ engine: { kind: "other", command: "x" } })).toMatchObject({ engine: "unidentified", label: "engine not identified as PK-Sim" });
  expect(evidenceOf({ engine: null })).toMatchObject({ engine: "unrecorded", label: "engine not recorded, not shown to be a PK-Sim result" });
  expect(evidenceOf({})).toMatchObject({ engine: "unrecorded" });
  const testOnly = evidenceOf({ engine: { kind: "pksim", command: "R" },
                                realData: { S4: { judged: 2, passable: false, label: "illustrative", notReal: ["A"], notEvaluable: [] },
                                            S1: { judged: 1, passable: true, label: "real", notReal: [], notEvaluable: [] } } });
  expect(testOnly).toEqual({ engine: "pksim", testOnly: ["S4"], label: "TEST ONLY: no real observed data" });
});

test("a failed or aborted campaign's cause comes from its stage notes", () => {
  const stage = (s: string, status: string, notes: string[] = []) => ({ stage: s, label: s, status, rounds: [], notes });
  expect(failureCause({ status: "FAILED", currentStage: "S2",
                        stages: [stage("S1", "PASSED", ["fine"]), stage("S2", "FAILED", ["the engine exited with code 3"])] }))
    .toEqual([{ stage: "S2", notes: ["the engine exited with code 3"] }]);
  expect(failureCause({ status: "ABORTED", currentStage: "S3", stages: [stage("S3", "ESCALATED", ["aborted by a signed decision"])] }))
    .toEqual([{ stage: "S3", notes: ["aborted by a signed decision"] }]);
  expect(failureCause({ status: "COMPLETED", currentStage: "S7", stages: [stage("S7", "PASSED", ["x"])] })).toEqual([]);
  expect(failureCause({ status: "FAILED", currentStage: "S0", stages: [] })).toEqual([]);
});

test("a campaign's address: on its project's Run screen, or its own page when it has no project", () => {
  expect(runHref("p 1")).toBe("/projects/p%201/run");
  expect(runHref("p1", "camp/1")).toBe("/projects/p1/run?campaign=camp%2F1");
  expect(runHref("p1", "c1", "package")).toBe("/projects/p1/run?campaign=c1&tab=package");
  expect(campaignHref({ id: "c1", project: "p1" })).toBe("/projects/p1/run?campaign=c1");
  expect(campaignHref({ id: "c 2", project: "" })).toBe("/campaigns/c%202");
  expect(latestFirst([{ id: "a" }, { id: "b" }, { id: "c" }]).map((c) => c.id)).toEqual(["c", "b", "a"]);
});

// --- the screen -----------------------------------------------------------------------------------------------------

function upsert(file: string, key: string, row: Record<string, unknown>) {
  let rows: Record<string, unknown>[] = [];
  try { rows = JSON.parse(readFileSync(file, "utf-8"))[key] ?? []; } catch { /* first row */ }
  writeFileSync(file, JSON.stringify({ [key]: [...rows.filter((r) => r.id !== row.id), row] }));
}

const ROOT = () => {
  const root = join(process.env.E2E_DATA_DIR!, "read-root", "dev");
  mkdirSync(root, { recursive: true });
  return root;
};
const stage = (s: string, status: string, notes: string[] = [], rounds: unknown[] = []) => ({ stage: s, label: s, status, rounds, notes });
const FIXTURE = { kind: "software-fixture", command: "seeded" };

function seedCampaign(row: Record<string, unknown>) {
  upsert(join(ROOT(), "campaigns.json"), "campaigns", {
    compound: "Runamide", question: "the oral dose in adults", modelRisk: "medium", budgetSeconds: 3600, elapsedSeconds: 600,
    currentStage: "S0", status: "RUNNING", stages: [], gof: [], ...row,
  });
}

async function project(request: APIRequestContext, name = "Runscreen") {
  const created = await request.post("/api/v1/projects", { headers: AUTH, data: { name: `${name} ${Date.now()}`, compound: "Runamide",
    question: "Does the tablet give the exposure the label claims?", model_risk: "medium" } });
  expect(created.ok(), await created.text()).toBeTruthy();
  return (await created.json()).data.id as string;
}

/** The plan read the Run screen makes, answered as the API would for a signed MAP (or as given). */
async function answerPlan(page: Page, view: Record<string, unknown>) {
  await page.route("**/api/v1/projects/*/plan:view", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ data: view, meta: { request_id: "", timestamp: "", api_version: "" }, errors: [] }),
  }));
}

test.afterAll(() => dropEscalations((r) => r.campaignId.startsWith("camp-run-")));

test("no campaign yet: the screen says what the start waits on and where, and the list says what to do", async ({ page, request }) => {
  const projectId = await project(request);
  await page.goto(`/projects/${projectId}/run`);
  await expect(page.getByRole("heading", { level: 1, name: "Run" })).toBeVisible();
  await expect(page.getByTestId("run-risk")).toBeVisible();
  const ready = page.getByTestId("run-readiness");
  await expect(ready).toContainText("No MAP yet");
  await expect(ready.getByRole("link")).toHaveAttribute("href", `/projects/${projectId}/map`);
  // the owner sees the start, held back with its reason
  await expect(page.getByTestId("run-start")).toBeDisabled();
  await expect(page.getByTestId("run-campaigns-none")).toContainText("No campaign has run in this project yet");
  await expect(page.getByTestId("run-campaign")).toHaveCount(0);
  // the old Run page's elements stay while the owner decides (D3): no uploaded study, so its card says what the
  // one-click door lacks, and the observed studies panel is there
  await expect(page.getByTestId("run-blocked")).toBeVisible();
  await expect(page.getByRole("button", { name: "Prepare the plan" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Observed studies" })).toBeVisible();
  // the questions of interest moved here from the Overview, with where each stands
  await expect(page.getByTestId("run-questions")).toContainText("Does the tablet give the exposure the label claims?");
  await page.screenshot({ path: test.info().outputPath("run-none.png"), fullPage: true });
});

test("the start runs the signed MAP's staged inputs and the screen shows the new campaign at its Run address", async ({ page, request }) => {
  const projectId = await project(request, "Runstart");
  const id = `camp-run-start-${Date.now()}`;
  await answerPlan(page, SIGNED);
  let sent: unknown = null;
  await page.route(`**/api/v1/projects/${projectId}/campaigns`, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    sent = route.request().postDataJSON();
    seedCampaign({ id, project: projectId, status: "QUEUED", engine: FIXTURE });  // what the runner writes before it answers
    await route.fulfill({ status: 202, contentType: "application/json",
                          body: JSON.stringify({ campaign_id: id, status: "QUEUED", status_url: `/api/v1/campaigns/${id}` }) });
  });
  await page.goto(`/projects/${projectId}/run`);
  const ready = page.getByTestId("run-readiness");
  await expect(ready).toContainText("MAP v2 signed by Dr Ada Lead");
  await expect(page.getByTestId("run-start-map")).toContainText("MAP v2");
  await page.getByTestId("run-start").click();
  await page.waitForURL(new RegExp(`/projects/${projectId}/run\\?campaign=${id}$`));
  expect(sent).toEqual(MAP.campaign);                                       // the same body Review & sign sent
  await expect(page.getByTestId("run-campaign")).toContainText(id);
  await expect(page.getByTestId("campaign-status")).toHaveText(/queued/i);
  // one campaign at a time: the start is held while it runs, and says so
  await expect(page.getByTestId("run-start")).toBeDisabled();
  await expect(page.getByTestId("run-start-why")).toContainText(`${id} is queued`);
  await page.screenshot({ path: test.info().outputPath("run-running.png"), fullPage: true });
});

test("shared to read: the start is held with one line saying who starts it, the notice, and the campaign is still followed", async ({ page, request }) => {
  const projectId = await project(request, "Runshared");
  const id = `camp-run-shared-${Date.now()}`;
  seedCampaign({ id, project: projectId, status: "COMPLETED", currentStage: "S7", engine: FIXTURE, stages: [stage("S7", "PASSED")] });
  await answerPlan(page, SIGNED);
  // the DEV sign-in owns every project: the members read of a project shared with this person to read (as may-change.spec)
  await page.route("**/api/v1/projects/*/members", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, data: { ...real.data, managed: true, owner: "ana", owner_name: "Ana", you_change_it: false } } });
  });
  await page.goto(`/projects/${projectId}/run`);
  await expect(page.getByTestId("run-start-readonly")).toContainText("Only the project's owner, Ana, starts a campaign");
  await expect(page.getByTestId("run-start")).toBeDisabled();                  // held, not hidden (the owner, 2026-12-11)
  await expect(page.getByTestId("read-only-notice")).toContainText("Ana");     // and the notice, once
  await expect(page.getByRole("button", { name: "Prepare the plan" })).toHaveCount(0);   // no uploaded study here
  await expect(page.getByTestId("run-readiness")).toContainText("MAP v2 signed by Dr Ada Lead");
  await expect(page.getByTestId("run-campaign")).toContainText(id);
});

test("uploaded studies: the old Run page's one-click door is on the Run screen too, the plan shown before it is signed", async ({ page, request }) => {
  const projectId = await project(request, "Rundoor");
  // an uploaded study (illustrative software test data, no simulation), as may-change.spec.ts gives it
  const studies = await request.post(`/api/v1/projects/${projectId}/studies`, { headers: AUTH, data: { studies: [{
    study_id: "iv", reference: "Illustrative IV profile (not clinical data)", origin: "ILLUSTRATIVE", route: "iv_bolus",
    dose_mg: 250, infusion_time_min: 5, formulation: "solution", food_state: "fasted", n: 12, n_timepoints: 4,
    profile: { times: [5, 30, 120, 480], values: [45, 24, 7, 0.35], time_unit: "min", unit: "µmol/l" } }] } });
  expect(studies.ok(), await studies.text()).toBeTruthy();
  await page.goto(`/projects/${projectId}/run`);
  await expect(page.getByTestId("overview-study-iv")).toBeVisible();      // the observed studies panel
  await expect(page.getByTestId("run-blocked")).toHaveCount(0);
  await expect(page.getByTestId("run-start")).toBeVisible();              // the start from a signed MAP, beside it
  // the door is the old page's own (its whole path, on a starting point's CPF, is campaign-monitor.spec.ts): here it
  // reaches the API, which says what this project still lacks
  await page.getByRole("button", { name: "Prepare the plan" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "no CPF for Runamide" })).toBeVisible();
});

test("an out-of-date MAP holds the start back with the reason, and names the version it would run", async ({ page, request }) => {
  const projectId = await project(request, "Runstale");
  await answerPlan(page, { ...SIGNED, artifact: { status: "STALE", stale_reasons: ["CPF/main changed: v1 → v2"] } });
  await page.goto(`/projects/${projectId}/run`);
  await expect(page.getByTestId("run-start")).toBeDisabled();
  const ready = page.getByTestId("run-readiness");
  await expect(ready).toContainText("MAP v2 is out of date (CPF/main changed: v1 → v2)");
  await expect(ready.getByRole("link")).toHaveAttribute("href", `/projects/${projectId}/map`);
  await expect(page.getByTestId("run-start-why")).toContainText("Held until the MAP is signed and current");
  await expect(page.getByTestId("run-start-map")).toContainText("MAP v2");
  // the new start waits on the MAP: the old card still says what the other door lacks (the owner, 2026-12-12)
  await expect(page.getByTestId("run-blocked")).toBeVisible();
});

test("the old Run card hides once the new start is ready, and stays hidden while a campaign it started runs (the owner, 2026-12-12)",
  async ({ page, request }) => {
    const projectId = await project(request, "Runcard");
    await answerPlan(page, SIGNED);
    await page.goto(`/projects/${projectId}/run`);
    await expect(page.getByTestId("run-readiness")).toContainText("MAP v2 signed by Dr Ada Lead");
    await expect(page.getByTestId("run-start")).toBeEnabled();
    await expect(page.getByTestId("run-blocked")).toHaveCount(0);           // the new start is ready: no old card
    // a campaign under way holds the start, which says so; the old card's list does not apply then either
    seedCampaign({ id: `camp-run-card-${Date.now()}`, project: projectId, status: "RUNNING", engine: FIXTURE });
    await page.reload();
    await expect(page.getByTestId("run-start")).toBeDisabled();
    await expect(page.getByTestId("run-start-why")).toContainText("one campaign runs at a time");
    await expect(page.getByTestId("run-blocked")).toHaveCount(0);
  });

test("this project's campaigns, latest first; the latest shown by default; another by ?campaign=; the report and delivery labelled",
     async ({ page, request }) => {
  const projectId = await project(request, "Runlist");
  const older = `camp-run-done-${Date.now()}`;
  const newer = `camp-run-live-${Date.now()}`;
  seedCampaign({ id: older, project: projectId, status: "COMPLETED", currentStage: "S7", engine: FIXTURE,
    stages: [stage("S0", "PASSED"), stage("S7", "PASSED")],
    gof: [{ name: "po-100 observed", time_h: [1, 2], concentration: [3, 2], unit: "ng/mL", kind: "observed" }],
    prediction: { intervals: { "EX-01": { AUC: { p5: 1, p50: 2, p95: 3, n: 100 } } } },
    package: { exportable: true, reproduction: { passes: true, compared: 4, failures: [] }, report: { md: "/nowhere/mar.md" },
               package_sha256: "cd".repeat(32), report_notes: [], report_issues: [], pksim_projects: [], project_notes: [] } });
  seedCampaign({ id: newer, project: projectId, status: "RUNNING", currentStage: "S1", engine: FIXTURE,
                 stages: [stage("S0", "PASSED"), stage("S1", "RUNNING")] });

  await page.goto(`/projects/${projectId}/run`);
  const rows = page.getByTestId("run-campaigns").locator("tbody tr");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText(newer);                           // latest first
  await expect(rows.nth(0).getByTestId("run-latest")).toHaveText("latest");  // the Overview's "Latest campaign" (OV-14)
  await expect(page.getByTestId("run-latest")).toHaveCount(1);
  await expect(rows.nth(1)).toContainText(older);
  await expect(rows.nth(0).getByTestId("fixture-chip")).toBeVisible();    // labelled on the list
  await expect(page.getByTestId("run-campaign")).toContainText(newer);    // the latest, by default
  await expect(page.getByTestId("campaign-status")).toHaveText(/running/i);

  await rows.nth(1).getByRole("link", { name: older, exact: true }).click();
  await page.waitForURL(new RegExp(`\\?campaign=${older}$`));
  await expect(page.getByTestId("run-campaign")).toContainText(older);
  await expect(page.getByTestId("campaign-tab-package")).toHaveText("Report and delivery");
  // tabs keep the campaign in the address
  await page.getByTestId("campaign-tab-fit").click();
  await page.waitForURL(new RegExp(`/projects/${projectId}/run\\?campaign=${older}&tab=fit$`));
  await expect(page.getByTestId("panel-fit").getByTestId("fixture-chip")).toBeVisible();
  await page.getByTestId("campaign-tab-prediction").click();
  await expect(page.getByTestId("panel-prediction").getByTestId("fixture-chip")).toBeVisible();
  await page.getByTestId("campaign-tab-package").click();
  const pkg = page.getByTestId("campaign-package");
  await expect(pkg.getByTestId("fixture-chip")).toBeVisible();
  await expect(pkg.getByTestId("downloads-label")).toContainText("software fixture, not a PK-Sim result");
  await expect(pkg.getByRole("button", { name: /Submission package.*software fixture/ })).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("run-completed.png"), fullPage: true });
});

test("an escalated campaign: the banner, and the decision opens from it with the campaign's label inside", async ({ page, request }) => {
  const projectId = await project(request, "Runescalated");
  const id = `camp-run-esc-${Date.now()}`;
  seedCampaign({ id, project: projectId, status: "ESCALATED", currentStage: "S2", engine: FIXTURE,
                 stages: [stage("S0", "PASSED"), stage("S2", "ESCALATED")] });
  upsert(join(ROOT(), "escalations.json"), "escalations", {
    id: `${id}-S2`, campaignId: id, stage: "S2", reasonCode: "ROUNDS_EXHAUSTED", evidence: "Seeded for the Run screen.",
    options: [{ id: "abort", label: "Stop the campaign", requiresSignature: true }],
  });
  await page.goto(`/projects/${projectId}/run?campaign=${id}`);
  const banner = page.getByTestId("run-escalation");
  await expect(banner).toContainText("Stage S2 waits on a decision: rounds exhausted");
  await page.screenshot({ path: test.info().outputPath("run-escalated-banner.png"), fullPage: true });
  await banner.getByTestId("open-decision").click();
  const popup = page.getByTestId("escalation-popup");
  await expect(popup).toContainText(`campaign ${id}, stage S2`);
  await expect(popup.getByTestId("decision-evidence-label")).toContainText("software fixture, not a PK-Sim result");
  await page.screenshot({ path: test.info().outputPath("run-escalated.png"), fullPage: true });
});

test("failed, no engine recorded, not recorded, unreadable, and another project's or no project's campaign", async ({ page, request }) => {
  const projectId = await project(request, "Runstates");
  const failed = `camp-run-failed-${Date.now()}`;
  const bare = `camp-run-bare-${Date.now()}`;
  const broken = `camp-run-broken-${Date.now()}`;
  const loose = `camp-run-loose-${Date.now()}`;
  seedCampaign({ id: failed, project: projectId, status: "FAILED", currentStage: "S1", engine: FIXTURE,
                 stages: [stage("S0", "PASSED"), stage("S1", "FAILED", ["the engine exited with code 3"])] });
  seedCampaign({ id: bare, project: projectId, status: "COMPLETED", currentStage: "S7", stages: [stage("S7", "PASSED")] });
  // a key today's record needs is missing: it cannot be shown, so it is named (409 on its own read); taken out at the end,
  // so the specs after this one that count unreadable campaigns (Home, the Overview) count only their own
  const file = join(ROOT(), "campaigns.json");
  upsert(file, "campaigns", { id: broken, project: projectId, compound: "Runamide" });
  seedCampaign({ id: loose, project: "", status: "COMPLETED", engine: FIXTURE });
  // an escalation with no campaign and no stage: it cannot be read, and one may wait on a decision (UX-08), taken out too
  const escFile = join(ROOT(), "escalations.json");
  const brokenEsc = `esc-run-broken-${Date.now()}`;
  upsert(escFile, "escalations", { id: brokenEsc });
  try {
    await statesOf(page, projectId, { failed, bare, broken, loose });
  } finally {
    const rows = (JSON.parse(readFileSync(file, "utf-8")).campaigns ?? []) as { id: string }[];
    writeFileSync(file, JSON.stringify({ campaigns: rows.filter((r) => r.id !== broken) }));
    const escs = (JSON.parse(readFileSync(escFile, "utf-8")).escalations ?? []) as { id: string }[];
    writeFileSync(escFile, JSON.stringify({ escalations: escs.filter((r) => r.id !== brokenEsc) }));
  }
});

async function statesOf(page: Page, projectId: string, { failed, bare, broken, loose }: Record<string, string>) {
  await page.goto(`/projects/${projectId}/run?campaign=${failed}`);
  await expect(page.getByTestId("campaign-cause")).toContainText("S1: the engine exited with code 3");
  // what cannot be read, in the Overview's words (UX-08), before the Overview retires
  await expect(page.getByTestId("run-campaigns-unreadable")).toContainText("1 campaign cannot be read: the latest may not be the one shown");
  await expect(page.getByTestId("run-campaigns-unreadable")).toContainText(broken);
  await expect(page.getByTestId("run-escalations-unreadable")).toContainText(/\d+ escalations? cannot be read: one may wait on a decision here/);
  await expect(page.getByTestId("run-escalations-problem")).toHaveCount(0);            // the list itself was read

  await page.goto(`/projects/${projectId}/run?campaign=${bare}`);
  await expect(page.getByTestId("run-campaign").getByTestId("engine-unrecorded").first()).toBeVisible();
  await expect(page.getByTestId("engine-warning")).toContainText("does not record the engine");
  await expect(page.getByTestId("run-campaigns").getByTestId("engine-unrecorded")).toHaveCount(1);

  await page.goto(`/projects/${projectId}/run?campaign=${broken}`);
  await expect(page.getByTestId("run-campaign-problem")).toContainText("cannot read");

  await page.goto(`/projects/${projectId}/run?campaign=camp-run-nowhere`);
  await expect(page.getByTestId("campaign-pending")).toBeVisible();

  await page.goto(`/projects/${projectId}/run?campaign=${loose}`);
  const elsewhere = page.getByTestId("run-campaign-elsewhere");
  await expect(elsewhere).toContainText("not one of this project's campaigns");
  await expect(elsewhere.getByRole("link")).toHaveAttribute("href", `/campaigns/${loose}`);
  // and it keeps its own page, unchanged
  await page.goto(`/campaigns/${loose}`);
  await expect(page.getByRole("heading", { name: "Runamide" })).toBeVisible();
}
