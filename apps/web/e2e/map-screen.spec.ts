// T92 · the MAP, step 2 of 3 (`/projects/{id}/map`; today's Review & sign, `/plan` showing the same until the switch).
// The signer reads what they sign beside the button and the signature's meaning; the MAP's state (draft, signed by whom
// and when, changed since signing) is read from the API and stays after a reload; after signing "Run the campaign" stays
// (the owner, 2026-12-11: Run gets its own start too) and "Go to Run" leads to Run; "Changes since signing" lists why the MAP is out of date,
// the deviations pending and signed (who, when, against which MAP, into which), the plan versions since the signature,
// the live validator and the changes from the MS-01 default; the room's model-risk rating stands beside the plan's. Who
// may sign is said to everyone. Software test data only (the DEV sign-in, the stub engine): nothing here is a simulation.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { AUTH, projectWithInputs } from "./fixtures/inputs";

test.use({ viewport: { width: 1600, height: 1200 } });

const STUDIES = [
  { study_id: "iv-250", route: "iv_infusion", dose_mg: 250 }, { study_id: "po-10", route: "oral", dose_mg: 10 },
  { study_id: "po-50", route: "oral", dose_mg: 50 },
];

type Violation = { id: string; severity: string; acknowledged: boolean };

/** The plan built, its model risk set and every warning accepted with a reason: nothing open on the validator. */
async function readyToSign(request: APIRequestContext, projectId: string) {
  const api = `/api/v1/projects/${projectId}`;
  expect((await request.get(`${api}/plan`, { headers: AUTH })).ok()).toBeTruthy();                  // built on first read
  const risk = await request.put(`${api}/plan/structure`, { headers: AUTH,
    data: { key: "model_risk", value: "medium", reason: "supports a decision with clinical evidence" } });
  expect(risk.ok(), await risk.text()).toBeTruthy();
  for (let i = 0; i < 12; i++) {
    const plan = (await (await request.get(`${api}/plan`, { headers: AUTH })).json()).data as { violations: Violation[] };
    expect(plan.violations.filter((v) => v.severity === "error"), "no validator error").toEqual([]);
    const open = plan.violations.filter((v) => v.severity === "warning" && !v.acknowledged);
    if (!open.length) return;
    const ack = await request.post(`${api}/plan/violations/${encodeURIComponent(open[0].id)}:acknowledge`, { headers: AUTH,
      data: { reason: "an accepted limitation of this test project" } });
    expect(ack.ok(), await ack.text()).toBeTruthy();
  }
  throw new Error("the validator kept warnings open");
}

/** The browser told the API's answer with other roles, or as a member who does not own the project. */
async function seenAs(page: Page, { roles, owns = true }: { roles?: string[]; owns?: boolean }) {
  if (roles) {
    await page.route("**/api/v1/me", async (route) => {
      const real = await (await route.fetch()).json();
      await route.fulfill({ json: { ...real, data: { ...real.data, roles, admin: false } } });
    });
  }
  if (!owns) {
    await page.route("**/api/v1/projects/*/members", async (route) => {
      const real = await (await route.fetch()).json();
      await route.fulfill({ json: { ...real, data: { ...real.data, you_change_it: false, owner: "someone-else",
                                                     owner_name: "Someone Else" } } });
    });
  }
}

test("the MAP: what is signed and its meaning, signed by after a reload, the changes since signing, then Run", async ({ page, request }) => {
  // the room rates the model risk high; the plan carries medium: both are shown, and that they differ (D5)
  const projectId = await projectWithInputs(request, "Mapamide", STUDIES, { brief: [{ path: "acceptance.tier", value: "high" }] });
  const api = `/api/v1/projects/${projectId}`;
  await readyToSign(request, projectId);

  await page.goto(`/projects/${projectId}/map`);
  await expect(page.getByRole("heading", { level: 1, name: "MAP" })).toBeVisible();      // the shell's step bar says "2 of 3"
  await expect(page.getByTestId("map-status")).toContainText("Draft");
  await expect(page.getByTestId("map-readiness")).toContainText("Ready to sign");
  // what is signed, beside the button, and what the signature means
  const what = page.getByTestId("map-what-you-sign");
  await expect(what.getByTestId("sign-objective")).not.toBeEmpty();
  await expect(what.getByTestId("sign-studies")).toContainText("iv-250");
  await expect(what.getByTestId("sign-estimate")).toBeVisible();
  await expect(what.getByTestId("sign-acceptance")).toContainText("medium");
  await expect(what.getByTestId("sign-acceptance")).toContainText("provisional (SME)");      // the ruleset's marker moves with it
  await expect(what.getByTestId("sign-budget")).toContainText("8 h");
  await expect(what.getByTestId("sign-limitations")).toBeVisible();
  await expect(what.getByTestId("sign-deviations")).toContainText("none");
  await expect(page.getByTestId("map-meaning")).toContainText("Approved");
  await expect(page.getByTestId("map-waiting-signer")).toHaveCount(0);          // the DEV sign-in is a MIDD lead

  // the room's rating beside the plan's (Credibility and model risk)
  await page.getByTestId("review-tab-credibility").click();
  await expect(page.getByTestId("review-tab-credibility")).toContainText("Credibility and model risk");
  await expect(page.getByTestId("room-risk")).toContainText("high");
  await expect(page.getByTestId("plan-risk")).toContainText("medium");
  await expect(page.getByTestId("risk-differs")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("map-draft.png"), fullPage: true });

  // signed: who and when, from the API; the campaign starts here as before, and the MAP also leads to Run
  await page.getByTestId("approve-and-sign").click();
  await expect(page.getByTestId("map-signed")).toContainText("MAP v1 signed by");
  await expect(page.getByTestId("map-status")).toContainText("Signed");
  await expect(page.getByTestId("run-campaign")).toBeVisible();                  // stays on the MAP (owner, 2026-12-11)
  await expect(page.getByTestId("go-to-run")).toHaveAttribute("href", `/projects/${projectId}/run`);
  await expect(page.getByTestId("approve-and-sign")).toBeDisabled();             // nothing waits for a signature
  await page.reload();
  await expect(page.getByTestId("map-signed")).toContainText(/MAP v1 signed by .+ on \d{1,2} \w{3} \d{4}, \d\d:\d\d UTC/);
  await expect(page.getByTestId("map-status")).toContainText("Signed");
  await expect(page.getByTestId("sign-acceptance")).toContainText("medium model risk");          // the review read in
  await page.screenshot({ path: test.info().outputPath("map-signed.png"), fullPage: true });

  // a change after the signature is a deviation: the MAP reads "changed since signing", and the tab says what and who
  // (a larger time budget: a change the validator has nothing to say about)
  const budget = await request.put(`${api}/plan/structure`, { headers: AUTH,
    data: { key: "campaign_budget_seconds", value: 36000, reason: "the client allows ten hours for the campaign" } });
  expect(budget.ok(), await budget.text()).toBeTruthy();
  await page.reload();
  await expect(page.getByTestId("map-status")).toContainText("Changed since signing");
  await expect(page.getByTestId("map-readiness")).toContainText("1 deviation");
  await expect(page.getByTestId("map-what-you-sign").getByTestId("sign-deviations")).toContainText("campaign_budget_seconds");
  await expect(page.getByTestId("map-what-you-sign").getByTestId("sign-budget")).toContainText("10 h");
  await expect(page.getByTestId("approve-and-sign")).toHaveText("Sign the deviation (1)");
  await page.getByTestId("review-tab-validator").click();
  await expect(page.getByTestId("review-tab-validator")).toContainText("Changes since signing");
  const deviations = page.getByTestId("changes-deviations");
  await expect(deviations.getByTestId("deviation-0")).toContainText("campaign_budget_seconds");
  await expect(deviations.getByTestId("deviation-0")).toContainText("pending");
  await expect(deviations.getByTestId("deviation-0")).toContainText("against MAP v1");
  await expect(deviations.getByTestId("deviation-0")).toContainText("the client allows ten hours for the campaign");
  await expect(page.getByTestId("changes-versions")).toContainText("campaign_budget_seconds");
  await expect(page.getByTestId("changes-stale")).toContainText("The signed MAP");
  await expect(page.getByTestId("validator-green")).toBeVisible();              // the live validator moved here
  await expect(page.locator("[data-testid='diff'], [data-testid='diff-empty']")).toBeVisible();   // and the MS-01 diff
  await page.screenshot({ path: test.info().outputPath("map-changes.png"), fullPage: true });
  await page.getByTestId("approve-and-sign").click();
  await expect(page.getByTestId("map-signed")).toContainText("MAP v2 signed by");
  await expect(deviations.getByTestId("deviation-0")).toContainText("signed into MAP v2");
  await expect(page.getByTestId("map-status")).toContainText("Signed");

  // the dead end the inventory flagged (MAP-32): a layout move after signing is no deviation, yet it makes the signed MAP
  // out of date; the step asks to sign again and the API has nothing to sign. The page says so, offering nothing.
  const plan = (await (await request.get(`${api}/plan`, { headers: AUTH })).json()).data;
  const layout = await request.put(`${api}/plan/layout`, { headers: AUTH,
    data: { layout: { ...plan.plan.layout, S1: { x: 40, y: 40 } } } });
  expect(layout.ok(), await layout.text()).toBeTruthy();
  const steps = (await (await request.get(`${api}/steps`, { headers: AUTH })).json()).data.steps;
  const review = steps.find((s: { step: string }) => s.step === "review");
  expect(review.state).toBe("needs_you");
  expect(review.reasons.join(" ")).toContain("sign again");
  const again = await request.post(`${api}/plan:sign`, { headers: AUTH, data: { note: "" } });
  expect(again.status()).toBe(409);
  await page.reload();
  await expect(page.getByTestId("map-nothing-to-sign")).toBeVisible();
  await expect(page.getByTestId("approve-and-sign")).toBeDisabled();
  await expect(page.getByTestId("go-to-run")).toBeVisible();                      // the signed MAP still stands for Run
  await expect(page.getByTestId("run-campaign")).toBeVisible();
});

test("each role reads who signs: the MIDD lead signs, others see why not; a member who does not own it is told", async ({ page, request }) => {
  const projectId = await projectWithInputs(request, "Rolamide", STUDIES);
  await readyToSign(request, projectId);

  // a curator who owns the project changes the plan; the signature is drawn, disabled, with why (the owner, 2026-12-11)
  await seenAs(page, { roles: ["modeler-curator"] });
  await page.goto(`/projects/${projectId}/map?tab=credibility`);
  await expect(page.getByTestId("map-waiting-signer")).toContainText("Waiting for the MIDD lead's signature");
  await expect(page.getByTestId("approve-and-sign")).toBeDisabled();
  await expect(page.getByTestId("approve-and-sign")).toHaveAccessibleDescription("Signing is the MIDD lead's (the reviewer role)");
  await expect(page.getByTestId("risk-and-budget").locator("select")).toBeVisible();
  await expect(page.getByTestId("map-not-owner")).toHaveCount(0);
  await page.unrouteAll({ behavior: "wait" });

  // a MIDD lead the project is shared with signs it, and is told that only the owner changes it
  await seenAs(page, { roles: ["modeler-reviewer"], owns: false });
  await page.goto(`/projects/${projectId}/map`);
  await expect(page.getByTestId("approve-and-sign")).toBeEnabled();
  await expect(page.getByTestId("map-not-owner")).toContainText("only the owner, Someone Else, changes this plan");
  await expect(page.getByTestId("map-not-owner")).toContainText("as a MIDD lead you still sign it");
  await expect(page.getByTestId("map-waiting-signer")).toHaveCount(0);
  await page.unrouteAll({ behavior: "wait" });

  // a viewer reads everything, the signature's meaning and what is signed included, with no control
  await seenAs(page, { roles: ["modeler-viewer"] });
  await page.goto(`/projects/${projectId}/map?tab=validator`);
  await expect(page.getByTestId("plan-read-only")).toBeVisible();
  await expect(page.getByTestId("approve-and-sign")).toHaveCount(0);
  await expect(page.getByTestId("map-waiting-signer")).toBeVisible();
  await expect(page.getByTestId("map-what-you-sign")).toBeVisible();
  await expect(page.getByTestId("map-meaning")).toBeVisible();
  await expect(page.getByTestId("validator").getByRole("button")).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("map-read-only.png"), fullPage: true });
  await page.unrouteAll({ behavior: "wait" });

  // the old address shows the same screen until the switch, and the old tab names still open their tab
  await page.goto(`/projects/${projectId}/plan?tab=changes`);
  await expect(page.getByRole("heading", { level: 1, name: "MAP" })).toBeVisible();
  await expect(page.getByTestId("review-tab-validator")).toHaveAttribute("aria-selected", "true");
});