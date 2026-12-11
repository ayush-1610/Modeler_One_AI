// The Run step's monitor for a project whose CPF and studies were loaded through the API from a starting point (the
// platform's registry, read by e2e/fixtures/starting_point.py: the `/templates` routes are retired, the console
// redesign's slice 9). Plus the two failure modes that used to be hidden behind sample data: a campaign that is not
// recorded, and an illustrative run. Since T92 the campaign is followed on its project's Run screen
// (`/projects/{id}/run?campaign=`); the Run screen starts only a MAP signed on the MAP (D3), so these uploaded-studies
// projects are started as the retired Run-page door did it, through the API: prepare, the MAP approval, the start.
import { execFileSync } from "node:child_process";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext } from "@playwright/test";

import { dropEscalations } from "./fixtures/escalations";
import { mapRecord, runHref, startBody, type Prepared } from "../lib/run-plan";

const AUTH = { Authorization: "Bearer dev" };
const TERMINAL = /completed|escalated|awaiting signature|aborted|failed/;

const REPO = resolve(__dirname, "../../..");

/** A project loaded from a starting point: its CPF and its studies, as the platform's registry gives them. */
async function fromTemplate(request: APIRequestContext, templateId: string) {
  const printed = execFileSync("uv", ["run", "python", join(__dirname, "fixtures", "starting_point.py"), templateId], { cwd: REPO }).toString();
  const template = JSON.parse(printed.trim().split("\n").pop()!);
  // an illustrative starting point is a demo: its project is exploratory and may sign TEST ONLY verdicts (plan §9.4)
  const exploratory = !template.real_data && !template.blank;
  const created = await request.post("/api/v1/projects", { headers: AUTH, data: {
    name: `${template.compound} ${Date.now()}`, compound: template.compound, question: template.question,
    model_risk: template.model_risk, exploratory } });
  expect(created.ok(), await created.text()).toBeTruthy();
  const projectId = (await created.json()).data.id as string;
  const cpf = await request.put(`/api/v1/projects/${projectId}/compounds/${template.compound}/cpf`, { headers: AUTH,
    data: { ...template.cpf, compound: template.compound } });
  expect(cpf.ok(), await cpf.text()).toBeTruthy();
  const studies = await request.post(`/api/v1/projects/${projectId}/studies`, { headers: AUTH, data: { studies: template.studies } });
  expect(studies.ok(), await studies.text()).toBeTruthy();
  return { projectId, compound: template.compound as string, questionId: (await created.json()).data.questions[0].id as string,
           studyIds: (template.studies as { study_id: string }[]).map((s) => s.study_id) };
}

/** The campaign of an uploaded-studies project, started as the retired Run-page door did: the plan prepared, its MAP
 *  approved (Part 11; the DEV sign-in's token carries the step-up), the start with what prepare staged. */
async function startOnApi(request: APIRequestContext, projectId: string, questionId: string, compound: string) {
  const prep = await request.post(`/api/v1/projects/${projectId}/questions/${questionId}/campaign:prepare`,
                                  { headers: AUTH, data: { compound } });
  expect(prep.ok(), await prep.text()).toBeTruthy();
  const prepared = (await prep.json()).data as Prepared;
  const signed = await request.post(`/api/v1/projects/${projectId}/signatures`, { headers: AUTH, data: {
    meaning: "Approved", record_type: "map_approval", ...mapRecord(projectId, prepared) } });
  expect(signed.ok(), await signed.text()).toBeTruthy();
  const started = await request.post(`/api/v1/projects/${projectId}/campaigns`, { headers: AUTH, data: startBody(prepared) });
  expect(started.ok(), await started.text()).toBeTruthy();
  return (await started.json()).campaign_id as string;
}

// a run that stops for a decision leaves an escalation open, and the decision pop-up asks for it on every page (the
// review inbox is gone, 2026-11-11): close it after each test (each waits for its run to stop), or it would sit over the
// next test's Run buttons and the next specs' pages
test.afterEach(() => dropEscalations());

test("a campaign on the published Dapagliflozin model's real data runs and is followed on the project's Run screen", async ({ page, request }) => {
  const { projectId, compound, questionId } = await fromTemplate(request, "dapagliflozin-osp");
  const campaignId = await startOnApi(request, projectId, questionId, compound);
  await page.goto(`/projects/${projectId}/run`);                            // Run (T92): the latest campaign by default
  await expect(page.getByTestId("api-problem")).toHaveCount(0);
  await expect(page.getByTestId("run-campaign")).toContainText(campaignId, { timeout: 60_000 });
  await expect(page.getByTestId("run-campaign").getByRole("heading", { name: new RegExp(compound) })).toBeVisible();
  // the monitor refreshes itself; wait for the campaign to finish or stop for a human decision
  await expect(page.getByTestId("campaign-status")).toHaveText(TERMINAL, { timeout: 8 * 60_000 });
  await expect(page.getByTestId("campaign-stage-S0")).toContainText("passed");
  // T-54: the influence map (parameters × studies) is drawn from the signed MAP and the working parameter set
  await page.getByTestId("campaign-tab-rounds").click();                    // the rounds' tab (slice 6)
  await expect(page.getByTestId("influence-map")).toBeVisible();
  await expect(page.getByTestId("influence-map")).toContainText("elim.hepatic.UGT1A9.clspec");
  await page.screenshot({ path: test.info().outputPath("monitor.png"), fullPage: true });
  // what produced the numbers is on the page: a stub run is flagged, a PK-Sim run is not
  if (process.env.E2E_ENGINE_COMMAND) await expect(page.getByTestId("engine-warning")).toHaveCount(0);
  else await expect(page.getByTestId("engine-warning")).toContainText("Not a PBPK result");
  // real data, not exploratory: no TEST ONLY studies and no Exploratory chip (UX-05, R16)
  await expect(page.getByTestId("real-data-studies")).toHaveCount(0);
  await page.goto(`/projects/${projectId}`);
  await expect(page.getByTestId("overview-head")).toBeVisible();
  await expect(page.getByTestId("exploratory-chip")).toHaveCount(0);

  // the project is listed on the home page, from the API
  await page.goto("/");
  await expect(page.getByRole("link", { name: new RegExp(`^${compound} `) }).first()).toBeVisible();
});

test("a campaign that is not recorded says so and never shows sample data", async ({ page }) => {
  await page.goto("/campaigns/does-not-exist");
  await expect(page.getByTestId("campaign-pending")).toBeVisible();
  await expect(page.getByText("sample data")).toHaveCount(0);
});

test("the illustrative example runs, but its verdicts are shown as test only (plan §9.4)", async ({ page, request }) => {
  const { projectId, studyIds, compound, questionId } = await fromTemplate(request, "aciclovir-illustrative");
  // an illustrative starting point makes an exploratory project, named so on its page (UX-05, R16)
  await page.goto(`/projects/${projectId}`);
  await expect(page.getByTestId("overview-head").getByTestId("exploratory-chip")).toBeVisible();
  const campaignId = await startOnApi(request, projectId, questionId, compound);
  await page.goto(runHref(projectId, campaignId));                          // Run (T92), this campaign
  await expect(page.getByTestId("campaign-status")).toHaveText(TERMINAL, { timeout: 8 * 60_000 });
  await expect(page.getByTestId("real-data-warning")).toContainText("TEST ONLY: no real observed data");
  // the studies behind it, by stage: the template's illustrative study is named (UX-05, R16)
  for (const id of studyIds) {
    await expect(page.getByTestId("real-data-studies").locator("code", { hasText: new RegExp(`^${id}$`) }).first()).toBeVisible();
  }
  await expect(page.getByTestId("real-data-studies")).toContainText("not real data:");
  // R22: a run on the stub engine says, beside its verdicts and in the campaign lists, that it is no PK-Sim result
  const fixture = !process.env.E2E_ENGINE_COMMAND;
  const shown = page.getByTestId("run-campaign");
  const chips = fixture ? 2 : 0;                                           // the campaign's head and the Stages panel
  await expect(shown.getByTestId("fixture-chip")).toHaveCount(chips);
  if (fixture) await expect(shown.getByTestId("fixture-chip").first()).toHaveText("software fixture, not a PK-Sim result");
  await expect(page.getByTestId(`run-row-${campaignId}`).getByTestId("fixture-chip")).toHaveCount(fixture ? 1 : 0);
  // the fold limit says where it comes from and that the SME has not signed it (UX-06, R04/C40): a label, the values unchanged
  const source = page.getByTestId("campaign-facts").getByTestId("fold-limit-source");
  await expect(source).toContainText(/the acceptance ruleset's AUC and Cmax limit for a (low|medium|high) model risk/);
  await expect(source).toContainText("UNVERIFIED until the SME signs it");
  await expect(source.getByRole("link")).toHaveAttribute("href", `/projects/${projectId}/map`);   // the MAP (T92)
  await page.getByTestId("campaign-tab-rounds").click();                    // each round's judged studies (slice 6)
  await expect(page.getByText(/0 of 1 real/).first()).toBeVisible();
  // the same words beside the AUC and Cmax verdicts that limit judges
  await expect(page.getByTestId("round-limit-source")).toContainText("UNVERIFIED until the SME signs it");
  await expect(shown.getByTestId("fixture-chip")).toHaveCount(chips);       // the head and the Round history panel

  // the campaign lists: every campaign, and the project's own on Run
  await page.goto("/campaigns");
  await expect(page.getByTestId(`campaign-row-${campaignId}`)).toBeVisible();
  await expect(page.getByTestId(`campaign-row-${campaignId}`).getByTestId("fixture-chip")).toHaveCount(fixture ? 1 : 0);
  await page.goto(`/projects/${projectId}/run`);
  const runRow = page.getByTestId(`run-row-${campaignId}`);
  await expect(runRow).toBeVisible();
  await expect(runRow.getByTestId("fixture-chip")).toHaveCount(fixture ? 1 : 0);
  // and the Projects list names the project exploratory
  await page.goto("/projects");
  await expect(page.getByTestId(`project-row-${projectId}`).getByTestId("exploratory-chip")).toBeVisible();
});
