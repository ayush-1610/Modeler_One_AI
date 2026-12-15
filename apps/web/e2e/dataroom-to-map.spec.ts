// From a delivery to a signed MAP (plan 2026-11-24 §7, phase 4, B10), on the made-up Exampleamide's delivery (software
// test data, never client data) with no LLM provider and no engine: the delivery is read, the agents' answers written
// straight into the store (as A6-A8 submit them); a person confirms the question card and takes the decisions, and sends
// the room to the model (signed); Start holds the room's drafts, confirmed by the person; Inputs asks only for what the
// delivery does not hold (lipophilicity, an elimination pathway), entered as a modeller would; Review & sign offers the
// room's VBE design (the reformulated tablet against the reference, and the observed BE from the room's own NCA), the
// person completes and saves it, and signs the MAP. A second send of the same delivery changes nothing the MAP rests on.
// Then the person runs the campaign from Review & sign, and it runs to an end on its page.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import { CAMPAIGN_WAIT_MIN } from "./fixtures/campaign-wait";
import { AUTH } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");

function fixture(...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", FIXTURE, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

// the canvas and the review are wide: a desktop viewport, as for a person signing
test.use({ viewport: { width: 1600, height: 1200 } });

test("a made-up delivery goes from the Data room through Start and Inputs to a signed MAP, and a second send changes nothing",
     async ({ page, request }) => {
  test.setTimeout(12 * 60_000);
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 100 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  const api = `/api/v1/projects/${projectId}`;
  const room = `${api}/dataroom`;

  // --- the Data room: read, the agents' answers, the card confirmed on the page, the decisions taken
  const zip = fixture("zip", mkdtempSync(join(tmpdir(), "dataroom-"))).zip as string;
  const up = await request.post(`${room}/uploads`, { headers: AUTH, multipart: {
    files: { name: "Exampleamide delivery.zip", mimeType: "application/zip", buffer: readFileSync(zip) } } });
  expect(up.ok(), await up.text()).toBeTruthy();
  expect((await request.post(`${room}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`${room}/run`, { headers: AUTH })).json()).data.state,
                    { timeout: 120_000 }).toBe("done");
  fixture("seed", join(process.env.E2E_DATA_DIR!, "read-root"), projectId);
  await page.goto(`/projects/${projectId}/dataroom?section=question`);
  await expect(page.getByTestId("question-text-shown")).toContainText("reformulated Exampleamide tablet");
  await page.getByTestId("question-confirm").click();
  await expect(page.getByTestId("question-confirmed")).toBeVisible();
  // the card confirmed drafts Start: the applications and the agencies are drafts until a person's word
  const byCard = (await (await request.get(`${api}/brief`, { headers: AUTH })).json()).data.brief.fields as
    Record<string, { status: string }>;
  expect([byCard["qoi.applications"].status, byCard["proj.agencies"].status]).toEqual(["DRAFTED", "DRAFTED"]);
  const decisions = (await (await request.get(room, { headers: AUTH })).json()).data.decisions as
    { id: string; suggested: string; on_inputs: boolean }[];
  expect(decisions.map((d) => d.id)).toContain("applications");
  // the population, sex, meal template and release model are left for Inputs (the owner's D1): sending is not held for them
  expect(decisions.filter((d) => d.on_inputs).map((d) => d.id).sort()).toEqual(
    ["meal:EX-01", "population:EX-01", "release-model:Exampleamide 100 mg reformulated", "sex:EX-01"]);
  for (const d of decisions.filter((x) => !x.on_inputs)) {
    const made = await request.post(`${room}/decisions/${encodeURIComponent(d.id)}`, { headers: AUTH,
      data: { chosen: d.suggested, reason: "as suggested" } });
    expect(made.ok(), await made.text()).toBeTruthy();
  }

  // --- Start: the room's question is confirmed with its card (one question card, D3), and its applications with the
  // person's choice in the room (P6, J-02); its scenarios are drafts; the person confirms them and rates M15
  await page.goto(`/projects/${projectId}/dataroom?section=question`);                // T18c: Start is the room's question section
  await expect(page.getByTestId("question-text-shown")).toContainText("reformulated Exampleamide tablet");
  const fields = (await (await request.get(`${api}/brief`, { headers: AUTH })).json()).data.brief.fields as
    Record<string, { status: string }>;
  const drafted = Object.entries(fields).filter(([, f]) => f.status === "DRAFTED").map(([path]) => path);
  expect(drafted).toEqual(expect.arrayContaining(["proj.agencies"]));
  expect(drafted).not.toContain("qoi.text");                                           // confirmed with the room's card
  expect(fields["qoi.applications"].status).toBe("CONFIRMED");                         // the choice in the room is a person's
  const scenarios = [0, 1].flatMap((i) => ["route", "food_state", "dose"].map((k) => `scenarios[${i}].${k}`));
  const start = await request.put(`${api}/brief`, { headers: AUTH, data: { changes: [
    ...[...drafted, ...scenarios].map((path) => ({ path, status: "CONFIRMED" })),
    ...([["m15.influence_rating", "low"], ["m15.consequence_rating", "medium"], ["acceptance.tier", "medium"],
         ["drug.modality", "small_molecule"], ["scope.pbpk_model", "full"], ["scope.site_of_action", "systemic"]] as const)
      .map(([path, value]) => ({ path, status: "EDITED", value })),
  ] } });
  expect(start.ok(), await start.text()).toBeTruthy();
  expect((await start.json()).data.start.problems).toEqual([]);

  // --- "Send to the model", on the page, once Start is finished (the owner's D4: Start's lock is on the send)
  await page.goto(`/projects/${projectId}/dataroom`);
  await page.getByTestId("rail-scenarios").click();
  await expect(page.getByTestId("publish-blocked")).toHaveCount(0);
  await expect(page.getByTestId("publish-counts")).toContainText("2 observed datasets");
  await expect(page.getByTestId("publish-send")).toBeDisabled();                   // why now is picked first, with a click
  await expect(page.getByTestId("publish-send")).toHaveAccessibleDescription("Pick why now first");     // UX-16: it says so
  await page.getByTestId("publish-reason-1").click();                             // "Confirmed with the client"
  await expect(page.getByTestId("publish-send")).toHaveAccessibleDescription("");  // enabled: nothing is said
  await page.getByTestId("publish-send").click();
  await expect(page.getByTestId("publish").getByRole("status")).toContainText("Signed");

  // --- Inputs: only what the delivery does not hold is asked for; a modeller enters it (made-up literature values)
  await page.goto(`/projects/${projectId}/inputs`);
  const missing = page.getByRole("region", { name: /Fill in what's missing/ });
  await expect(missing.getByRole("heading")).toContainText("(2)");                      // the molar mass etc. are the delivery's
  await expect(missing.getByRole("rowheader", { name: "Lipophilicity" })).toBeVisible();
  await expect(missing.getByRole("rowheader", { name: /An elimination pathway/ })).toBeVisible();
  expect((await request.post(`${api}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();
  for (const [req_id, target, value, unit, conditions] of [
    ["REQ-phys.logp", "phys.logp", 2.1, null, { type: "logP", pH: "7.4", method: "shake flask, measured" }],
    ["REQ-elim.pathway", "elim.hepatic.total.plasma_clearance", 4.2, "ml/min/kg", {}],
  ] as const) {
    const r = await request.post(`${api}/evidence`, { headers: AUTH, data: { req_id, target, value, unit, conditions,
      source_type: "PUBLICATION", doi: "10.1/made-up", year: 2020 } });
    expect(r.ok(), await r.text()).toBeTruthy();
    const id = (await r.json()).data.id as string;
    expect((await request.post(`${api}/evidence/${id}:decide`, { headers: AUTH,
      data: { state: "ACCEPTED", reason: "checked" } })).ok()).toBeTruthy();
  }
  // the room's proposals wait on Individuals, each with why and its source: one arm confirmed as proposed, the other
  // with another meal template
  const waiting = await request.post(`${api}/inputs:assemble`, { headers: AUTH });
  expect((await waiting.json()).data.readiness.content.checks).toContainEqual(expect.objectContaining({
    check: "the Data room's proposals confirmed (D1)", ok: false }));
  await page.goto(`/projects/${projectId}/inputs?tab=individuals`);
  const proposals = page.getByTestId("dataroom-proposals");
  await expect(proposals.getByTestId("proposal-EX-01-A")).toContainText("Asian (Tanaka 1996)");
  await expect(proposals.getByTestId("proposal-EX-01-A")).toContainText("EX-01 synopsis.pdf · p1, line 5");
  await page.screenshot({ path: test.info().outputPath("inputs-dataroom-proposals.png"), fullPage: true });
  await proposals.getByTestId("proposal-confirm-EX-01-A").click();
  await expect(proposals.getByTestId("proposal-EX-01-A")).toHaveCount(0);
  await proposals.getByTestId("proposal-meal-EX-01-B").selectOption("Meal: High-fat breakfast (Human)");
  await proposals.getByTestId("proposal-confirm-EX-01-B").click();
  await expect(page.getByTestId("dataroom-proposals")).toHaveCount(0);
  // the release model of the reformulated tablet (its profile levels off at 87 %), confirmed on Formulations
  await page.goto(`/projects/${projectId}/inputs?tab=formulations`);
  const release = page.getByTestId("release-models").getByTestId("proposal-Exampleamide_100_mg_reformulated");
  await expect(release).toContainText("Weibull fitted to the profile as measured");
  await expect(release).toContainText("the highest mean is 87 %");
  await release.getByTestId("release-confirm-Exampleamide_100_mg_reformulated").click();
  await expect(page.getByTestId("release-models")).toHaveCount(0);
  const evidence = (await (await request.get(`${api}/evidence`, { headers: AUTH })).json()).data.datasets as
    { study: { study_id: string; meals: { template: string }[] } }[];
  expect(evidence.find((d) => d.study.study_id === "EX-01-B")!.study.meals.map((m) => m.template))
    .toEqual(["Meal: High-fat breakfast (Human)", "Meal: High-fat breakfast (Human)"]);
  const assembled = await request.post(`${api}/inputs:assemble`, { headers: AUTH });
  expect((await assembled.json()).data.readiness.content.ready).toBeTruthy();
  // the delivery gives no permeability: Inputs shows PK-Sim's calculated one, no value of ours, and a value can be added
  await page.goto(`/projects/${projectId}/inputs`);
  await expect(page.getByTestId("calculated-perm.intestinal")).toHaveText("calculated by PK-Sim");
  await expect(page.getByTestId("add-open-perm.intestinal")).toBeVisible();
  await page.getByTestId("record-perm.intestinal").screenshot({ path: test.info().outputPath("inputs-calculated-permeability.png") });

  // no IV study trains S1: S2 may also fit elimination by default, and a person may switch it off (T1c)
  await page.goto(`/projects/${projectId}/plan?tab=estimation`);
  await expect(page.getByTestId("s2-elimination-state")).toHaveText("S2 may also fit elimination");
  await expect(page.getByTestId("s2-elimination-toggle")).toHaveText("Absorption only at S2");
  await page.getByTestId("s2-elimination").screenshot({ path: test.info().outputPath("estimation-s2-elimination.png") });

  // --- Review & sign: the room's VBE design offered (the reformulated tablet the question asks about), taken, completed
  await page.goto(`/projects/${projectId}/plan?tab=applications`);
  const vbe = page.getByTestId("vbe-panel");
  await expect(vbe.getByTestId("vbe-suggested-test")).toContainText("Exampleamide_100_mg_reformulated");
  await expect(vbe.getByTestId("vbe-suggested-reference")).toContainText("Refamide_100_mg");
  await expect(vbe.getByTestId("vbe-suggested-be")).toContainText("the room's own NCA");
  await vbe.getByTestId("vbe-use-suggested").click();
  await expect(vbe.getByTestId("vbe-test_formulation")).toHaveValue("Exampleamide_100_mg_reformulated");
  await expect(vbe.getByTestId("vbe-reference_formulation")).toHaveValue("Refamide_100_mg");
  await expect(vbe.getByTestId("vbe-be-AUC_inf-gmr")).not.toHaveValue("");
  // what is never defaulted stays the person's: the variability (a harvested PK-Sim path), the trial size, seed, threshold
  await vbe.getByTestId("vbe-variability-add").click();
  await vbe.getByLabel("parameter 1").fill("Organism|Lumen|Stomach|Gastric emptying time");
  await vbe.getByLabel("CV 1").fill("30");
  await vbe.getByLabel("source 1").fill("made-up crossover study");
  await vbe.getByTestId("vbe-n_subjects").fill("24");
  await vbe.getByTestId("vbe-n_trials").fill("100");
  await vbe.getByTestId("vbe-seed").fill("20261124");
  await vbe.getByTestId("vbe-pos_threshold").fill("0.8");
  await vbe.getByTestId("vbe-reason").fill("the VBE design for the reformulated tablet");
  await vbe.getByTestId("vbe-save").click();
  await expect(page.getByTestId("vbe-problems")).toHaveCount(0);

  // the room's decisions are limitations the signer reads
  await page.getByTestId("review-tab-credibility").click();
  await expect(page.getByTestId("limitations")).toContainText("Data room decision, Applications of the question");
  await page.getByTestId("review-tab-validator").click();
  for (let i = 0; i < 6 && !(await page.getByTestId("validator-green").isVisible()); i++) {
    const warning = page.locator("[data-testid^='violation-']").first();
    const id = (await warning.getAttribute("data-testid"))!;
    await warning.getByPlaceholder("accept it because…").fill("an accepted limitation of this test project");
    await warning.getByRole("button", { name: "Acknowledge" }).click();
    await expect(page.getByTestId(id)).toHaveCount(0);
  }
  await expect(page.getByTestId("validator-green")).toBeVisible();
  await page.getByTestId("approve-and-sign").click();
  await expect(page.getByTestId("map-signed")).toContainText("MAP v1 signed");

  // --- the MAP: the room's question, the VBE design as saved, the room's decisions among its limitations
  const plan = (await (await request.get(`${api}/plan`, { headers: AUTH })).json()).data;
  expect(plan.signed).toBe(true);
  const map = JSON.parse(readFileSync(fileURLToPath(plan.map.campaign.map_uri as string), "utf-8"));
  expect(map.status).toBe("SIGNED");
  expect(map.objective).toBe("Does the reformulated Exampleamide tablet perform like the reference product in vivo?");
  const [design] = map.applications as { template: string; inputs: Record<string, unknown> }[];
  expect(design.template).toBe("vbe-crossover");
  expect(design.inputs).toMatchObject({ test_formulation: "Exampleamide_100_mg_reformulated",
    reference_formulation: "Refamide_100_mg", n_subjects: 24, n_trials: 100, seed: 20261124, pos_threshold: 0.8 });
  expect((design.inputs.observed_be as { source: string }).source).toContain("the room's own NCA");
  // the delivery gives no permeability: PK-Sim's calculated one, no value of ours, fittable at S2 within MS-01's bounds (T1a)
  const perm = (map.cpf_parameters as { id: string }[]).find((p) => p.id === "perm.intestinal");
  expect(perm).toMatchObject({ value: null, unit: "cm/min", status: "DERIVED", source: "calculated", fittable_stages: ["S2"],
    bounds: { lower: 1e-7, upper: 1e-2, scale: "log" } });
  expect((map.split_limitations as string[]).some((l) => l.startsWith("Data room proposal, Release model for Exampleamide 100 mg "
    + "reformulated: Weibull fitted to the profile as measured, chosen on Inputs"))).toBe(true);
  expect((map.split_limitations as string[]).some((l) => l.startsWith("Data room proposal, Population for EX-01: Asian (Tanaka 1996), "
    + "chosen on Inputs"))).toBe(true);

  // --- a second send of the same delivery: nothing new, the MAP stays signed, and there is nothing to sign again
  const again = await request.post(`${room}/publish`, { headers: AUTH, data: { reason: "sent again by mistake" } });
  expect(again.ok(), await again.text()).toBeTruthy();
  expect((await again.json()).data).toMatchObject({ evidence: 0, datasets: 0, superseded: 0 });
  const after = (await (await request.get(`${api}/plan`, { headers: AUTH })).json()).data;
  expect(after.signed).toBe(true);
  expect(after.map.map_sha256).toBe(plan.map.map_sha256);
  const twice = await request.post(`${api}/plan:sign`, { headers: AUTH, data: {} });
  expect(twice.status()).toBe(409);
  expect(await twice.text()).toContain("has not changed since");
  const steps = (await (await request.get(`${api}/steps`, { headers: AUTH })).json()).data.steps as
    { step: string; state: string; reasons: string[] }[];
  expect(steps.find((s) => s.step === "review")?.state).toBe("done");
  expect(steps.find((s) => s.step === "run")?.reasons).toEqual(["The MAP is signed: start the campaign on Run"]);

  // the Run screen (T92) offers the same start on this signed MAP, naming it (its click is run-screen.spec.ts's; one
  // campaign is started here, from Review & sign, as before, while the owner decides where the start lives)
  await page.goto(`/projects/${projectId}/run`);
  await expect(page.getByTestId("run-readiness")).toContainText("MAP v1 signed");
  await expect(page.getByTestId("run-start-map")).toContainText("MAP v1");
  await expect(page.getByTestId("run-start")).toBeEnabled();

  // --- the campaign, started where a person starts it (Review & sign), runs to an end and shows on its page: the user's
  // whole path from the delivery to results (the owner's end-to-end goal, 2026-12-04). On the stub engine the curves are
  // synthetic and flagged; the same steps on the server's PK-Sim are the evidence run.
  await page.goto(`/projects/${projectId}/plan`);
  await page.getByTestId("run-campaign").click();
  await page.waitForURL(/\/campaigns\/[^/]+$/);
  await expect(page.getByTestId("api-problem")).toHaveCount(0);
  await expect(page.getByTestId("campaign-status")).toHaveText(/completed|escalated|awaiting signature|aborted|failed/,
    { timeout: CAMPAIGN_WAIT_MIN * 60_000 });
  await page.screenshot({ path: test.info().outputPath("campaign.png"), fullPage: true });
  await expect(page.getByTestId("campaign-status")).not.toHaveText(/aborted|failed/);
  await expect(page.getByTestId("campaign-stage-S0")).toContainText("passed");
  // S2 may fit the permeability PK-Sim calculates (T1a): its diagnosis chooses that fit, where before T1 only the
  // solubility was left. The stub engine exports no model file, so the fit itself runs only on PK-Sim
  // (E2E_ENGINE_COMMAND); there S2 should end without escalating.
  await expect(page.getByText(/Fit candidates the diagnosis may use at S2: perm\.intestinal/)).toBeVisible();
  await page.getByTestId("campaign-tab-rounds").click();
  await expect(page.getByTestId("round-history")).toContainText("fit perm.intestinal");
  if (!process.env.E2E_ENGINE_COMMAND) await expect(page.getByTestId("engine-warning")).toContainText("Not a PBPK result");

  // --- one campaign at a time (PD-01): while this one waits on a person, the MAP holds the next start and says why, and
  // the API refuses it whichever page asks
  if (/escalated|awaiting signature/.test(await page.getByTestId("campaign-status").innerText())) {
    await page.goto(`/projects/${projectId}/map`);
    await expect(page.getByTestId("map-readiness")).toContainText("one campaign runs at a time");
    await expect(page.getByTestId("map-readiness")).not.toContainText("The campaign can start");
    await expect(page.getByTestId("run-campaign")).toBeDisabled();
    const staged = (await (await request.get(`${api}/plan`, { headers: AUTH })).json()).data.map.campaign;
    const second = await request.post(`${api}/campaigns`, { headers: AUTH, data: staged });
    expect(second.status()).toBe(409);
    expect((await second.json()).detail).toContain("one campaign of a project runs at a time");
  }

  // --- a source cited from the Data room opens at its place, wherever it is shown (PD-02): a study's population, filled
  // from the room, on its page of the PDF; a compound value on its cell of the sheet
  await page.goto(`/projects/${projectId}/dataroom?section=question`);
  await page.locator(".brief-list").getByRole("button", { name: /synopsis\.pdf/ }).first().click();
  const peek = page.getByTestId("source-peek");
  await expect(peek.getByTestId("room-source").getByTestId("source-page").locator("img")).toBeVisible();
  await expect(peek.getByTestId("source-highlight")).toBeVisible();
  await expect(peek.getByText("no such document page")).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("room-source-page.png") });
  await peek.getByTestId("source-peek-close").click();
  await page.goto(`/projects/${projectId}/inputs?tab=compound`);
  await page.getByTestId("peek-phys.solubility.ref").click();
  await expect(peek.getByTestId("source-cell")).toHaveText("0.21");
  await page.screenshot({ path: test.info().outputPath("room-source-cell.png") });

  // --- one moment reads the same on every screen, its zone said (PD-03)
  await page.goto(`/projects/${projectId}/map`);
  const signedAt = /\d{1,2} \w{3} \d{4}, \d\d:\d\d UTC/.exec(await page.getByTestId("map-signed").innerText())?.[0];
  expect(signedAt).toBeTruthy();
  await page.goto(`/projects/${projectId}/run`);
  await expect(page.getByTestId("run-readiness")).toContainText(signedAt!);
  await page.goto(`/projects/${projectId}/dataroom`);
  await expect(page.getByText(/Sent to PK-Sim by .+ at \d{1,2} \w{3} \d{4}, \d\d:\d\d UTC/).first()).toBeVisible();
});
