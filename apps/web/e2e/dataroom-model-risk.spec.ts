// The model risk (ICH M15) in the Data room (T18b-3; parity v2 S4a to S4d): moved exactly as it is on Start (the owner,
// 2026-12-09), so each row is set in the room's question section, stands after a reload, and is held by the brief (the
// same API Start writes to, no second path). The rule and its content stay UNVERIFIED. The browser flows run with no LLM
// provider, so a fixture writes the suggestion as agent A1 would (DRAFTED, through the brief's own functions).
import { execFileSync } from "node:child_process";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { AUTH } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");

function fixture(script: string, ...args: string[]) {
  execFileSync("uv", ["run", "python", join(__dirname, "fixtures", script), join(process.env.E2E_DATA_DIR!, "read-root"), ...args],
               { cwd: REPO });
}

async function room(request: APIRequestContext, page: Page, drug: string, suggest?: string[]) {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: drug, extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nDose selection support.") } } });
  expect(made.ok(), await made.text()).toBeTruthy();
  const id = (await made.json()).data.project_id as string;
  if (suggest) fixture("agent_suggestion.py", id, ...suggest);
  await page.goto(`/projects/${id}/dataroom?section=question`);
  await expect(page.getByTestId("room-risk")).toBeVisible();
  return id;
}

type Rec = { value: unknown; status: string };
async function fields(request: APIRequestContext, id: string) {
  const got = await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH });
  return (await got.json()).data.brief.fields as Record<string, Rec>;
}

test("S4a: the ratings, the tier among the admitted tiers and \"Why this tier\" are set in the room", async ({ page, request }) => {
  const id = await room(request, page, "Riskamide");
  const risk = page.getByTestId("start-risk");
  await expect(risk).toContainText("Model risk (ICH M15)");
  await expect(page.getByTestId("risk-tier")).toHaveCount(0);                         // rate both first
  await page.getByTestId("risk-influence-medium").click();
  await page.getByTestId("risk-consequence-high").click();
  // medium/high admits more than one tier: only those are offered, the stricter pre-selected, and a reason is asked
  await expect(page.getByTestId("risk-tier-low")).toHaveCount(0);
  await expect(page.getByTestId("risk-tier-high")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("risk-criteria")).toContainText("UNVERIFIED");          // shown where Start shows it
  await expect(page.getByTestId("risk-save")).toBeDisabled();
  await page.getByTestId("risk-tier-medium").click();
  await page.getByTestId("risk-why").fill("The dose is also confirmed in a clinical study before use");
  await page.getByTestId("risk-save").click();
  await expect(page.getByTestId("risk-current")).toHaveText("Saved: medium");

  await page.reload();
  await expect(page.getByTestId("risk-current")).toHaveText("Saved: medium");
  await expect(page.getByTestId("risk-influence-medium")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("risk-why")).toHaveValue("The dose is also confirmed in a clinical study before use");
  const f = await fields(request, id);
  expect([f["m15.influence_rating"].value, f["m15.consequence_rating"].value, f["acceptance.tier"].value]).toEqual(["medium", "high", "medium"]);
  expect(f["m15.risk_justification"].value).toBe("The dose is also confirmed in a clinical study before use");

  // an open question on a model-risk field (T18b-2 left these out of its list) is answered here
  fixture("agent_question.py", id, "m15.influence_rating", "Is the model the only evidence for the dose?");
  await page.reload();
  const questions = page.getByTestId("room-risk-questions");
  await expect(questions).toContainText("Is the model the only evidence for the dose?");
  await expect(page.getByTestId("brief-other-questions")).toHaveCount(0);
  await page.getByTestId("start-risk").screenshot({ path: test.info().outputPath("room-model-risk.png") });
});

test("R-20 (T92): \"Why this tier\" stays filled after the model risk is saved with the drafted reason", async ({ page, request }) => {
  const why = "The ratings differ: the stricter model risk, high, as the model influence is high";
  const id = await room(request, page, "Whyamide", ["high", "medium", why]);
  await expect(page.getByTestId("risk-why")).toHaveValue(why);                     // the draft, pre-filled
  await expect(page.getByTestId("risk-tier-high")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("risk-save").click();
  await expect(page.getByTestId("risk-current")).toHaveText("Saved: high");
  await expect(page.getByTestId("risk-why")).toHaveValue(why);                     // after the save
  await page.reload();
  await expect(page.getByTestId("risk-why")).toHaveValue(why);                     // and after a reload
  const f = await fields(request, id);
  expect(f["m15.risk_justification"].value).toBe(why);
  await page.getByTestId("start-risk").screenshot({ path: process.env.T92_SHOTS ? join(process.env.T92_SHOTS, "room-model-risk-why.png")
    : test.info().outputPath("room-model-risk-why.png") });

  // as on project 1 (T66 re-run R-20): the brief's drafts confirmed all at once first, then the model risk saved again
  const other = await room(request, page, "Whyconfirmamide", ["high", "medium", why]);
  const all = page.getByTestId("brief-confirm-all");
  if (await all.count()) await all.click();
  await expect(page.getByTestId("risk-why")).toHaveValue(why);
  if (await page.getByTestId("risk-save").isEnabled()) await page.getByTestId("risk-save").click();
  await expect(page.getByTestId("risk-current")).toHaveText("Saved: high");
  await page.reload();
  await expect(page.getByTestId("risk-why")).toHaveValue(why);
  expect((await fields(request, other))["m15.risk_justification"].value).toBe(why);
});

test("S4b: a suggested rating is taken, or kept with a reason, in the room", async ({ page, request }) => {
  test.setTimeout(120_000);
  const id = await room(request, page, "Suggestamide", ["medium", "high"]);
  await expect(page.getByTestId("risk-influence-medium")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("risk-influence-preselected")).toContainText("The intake agent suggests medium; save");
  // the person picks another influence and keeps the suggested consequence (high/high admits one tier)
  await page.getByTestId("risk-influence-high").click();
  await page.getByTestId("risk-save").click();
  await expect(page.getByTestId("risk-current")).toHaveText("Saved: high");
  // the influence differs: "Take medium"
  await expect(page.getByTestId("risk-influence-differs")).toContainText("You rated high; the intake agent suggested medium.");
  await expect(page.getByTestId("risk-influence-take")).toHaveText("Take medium");
  await page.getByTestId("risk-influence-take").click();
  await expect(page.getByTestId("risk-influence-medium")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("risk-tier-high").click();
  await page.getByTestId("risk-why").fill("A wrong dose would harm patients, whatever the model's share of the evidence");
  await page.getByTestId("risk-save").click();
  await expect(page.getByTestId("risk-influence-agrees")).toContainText("the same: medium");
  // the person keeps a different consequence
  await page.getByTestId("risk-consequence-medium").click();
  await page.getByTestId("risk-tier-medium").click();
  await page.getByTestId("risk-save").click();
  // the consequence differs: "Keep medium, and say why"
  const differs = page.getByTestId("risk-consequence-differs");
  await expect(differs).toContainText("or keep medium, and say why");
  await expect(page.getByTestId("risk-consequence-keep")).toBeDisabled();
  await expect(page.getByTestId("risk-consequence-keep")).toHaveAccessibleDescription("Say why first");     // UX-16
  await page.getByTestId("risk-consequence-reason").fill("The dose is also confirmed in a clinical study before use");
  await page.getByTestId("risk-consequence-keep").click();
  await expect(page.getByTestId("risk-consequence-kept")).toHaveText("Kept medium: The dose is also confirmed in a clinical study before use");

  await page.reload();
  await expect(page.getByTestId("risk-consequence-kept")).toHaveText("Kept medium: The dose is also confirmed in a clinical study before use");
  const f = await fields(request, id);
  expect(f["m15.influence_rating"].value).toBe("medium");
  expect(f["m15.consequence_differs"].value).toBe("The dose is also confirmed in a clinical study before use");
});

test("S4c: the rationales m15.influence and m15.consequence are written in the room", async ({ page, request }) => {
  const id = await room(request, page, "Reasonamide");
  for (const [path, text] of [["m15.influence", "The model is the main evidence for the paediatric dose"],
                              ["m15.consequence", "A wrong dose could reach children before any clinical check"]]) {
    await page.getByTestId(`edit-${path}`).click();
    await page.getByTestId(`input-${path}`).fill(text);
    await page.getByTestId(`save-${path}`).click();
    await expect(page.getByTestId(`start-field-${path}`)).toContainText(text);
  }
  await page.reload();
  await expect(page.getByTestId("start-field-m15.influence")).toContainText("The model is the main evidence for the paediatric dose");
  const f = await fields(request, id);
  expect(f["m15.influence"].value).toBe("The model is the main evidence for the paediatric dose");
  expect(f["m15.consequence"].value).toBe("A wrong dose could reach children before any clinical check");
});

test("S4d: the internal target's default applies, is emptied, and comes back with \"Use the default (10 %)\" in the room",
  async ({ page, request }) => {
    const id = await room(request, page, "Targetamide", ["medium", "high"]);
    await expect(page.getByTestId("risk-target-input")).toHaveValue("10");
    await expect(page.getByTestId("risk-target-default")).toContainText("applies once the model risk is saved");
    await page.getByTestId("risk-why").fill("A wrong dose would reach patients on the model's word alone");
    await page.getByTestId("risk-save").click();
    await expect(page.getByTestId("risk-target-default")).toContainText("applied; change it, or empty it for none");
    await page.getByTestId("risk-target-input").fill("");
    await page.getByTestId("risk-target-save").click();
    await expect(page.getByTestId("risk-target-none")).toContainText("none: the tier's limits alone");
    expect((await fields(request, id))["acceptance.internal_target_pe"].status).toBe("NOT_APPLICABLE");
    await page.reload();
    await expect(page.getByTestId("risk-target-use-default")).toHaveText("Use the default (10 %)");
    await page.getByTestId("risk-target-use-default").click();
    await expect(page.getByTestId("risk-target-default")).toContainText("applied");
    await expect(page.getByTestId("risk-target-input")).toHaveValue("10");
    expect((await fields(request, id))["acceptance.internal_target_pe"].status).toBe("MISSING");
  });
