// The platform owner's console (docs/plans/2026-11-10-admin-console.md) is for the realm role modeler-admin only. The
// development sign-in does not hold it, so it sees no link to the console and, at every console address, the app's own
// 404 — not the console's head, its tabs or a refusal naming the role — so the console is not disclosed. The API's 403
// is unchanged and is checked in services/api/tests/test_admin_api.py, with the console's own answers.
// (Changed 2026-11-11, audit item 12: this test used to expect the "platform's owner only" refusal card, which is gone.)
import { expect, test } from "@playwright/test";
import { ANOTHER_MODEL, checkChip, firstModel, modelOptions, pickList } from "../lib/agent-models";

test("a person who is not the platform's owner gets no console link and finds no page at its address", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("dash-new-project")).toBeVisible();
  await expect(page.getByTestId("signed-in").or(page.getByTestId("dev-sign-in"))).toBeVisible();
  await expect(page.getByTestId("nav-admin")).toHaveCount(0);

  for (const address of ["/admin", "/admin/usage", "/admin/companies/dev-tenant", "/admin/limits", "/admin/people", "/admin/models", "/admin/keys",
                         "/admin/pipeline", "/admin/system"]) {
    await page.goto(address);
    // The page's content, not response.status(): the root loading boundary streams, so a 404 may arrive as HTTP 200.
    await expect(page.getByTestId("page-not-found")).toContainText("There is no page here");
    await expect(page.getByTestId("admin-hero")).toHaveCount(0);
    await expect(page.getByTestId("admin-tabs")).toHaveCount(0);
    await expect(page.getByText("Admin console")).toHaveCount(0);
    await expect(page.getByTestId("admin-companies")).toHaveCount(0);
    await expect(page.getByTestId("usage-runs")).toHaveCount(0);
    await expect(page.getByTestId("admin-keys")).toHaveCount(0);
    await expect(page.getByTestId("admin-agents")).toHaveCount(0);
    // nor an agent's one-click models (plan 2026-11-21 v2 §9), nor its model's status and Test (P21)
    await expect(page.getByTestId(/^agent-choices?-/)).toHaveCount(0);
    await expect(page.getByTestId(/^agent-(check|test|status)-/)).toHaveCount(0);
    await expect(page.getByTestId("admin-limits")).toHaveCount(0);
    await expect(page.getByTestId("limit-warnings")).toHaveCount(0);
    await expect(page.getByTestId("pipeline-health")).toHaveCount(0);
    await expect(page.getByTestId("system-page")).toHaveCount(0);
  }
});

// Plan 2026-11-28-one-journey P21 (the audit's LLM-02): the Models page picks an agent's model from its provider's own
// ids, and shows the provider's answer about it as the row's status chip beside "Runs on now", with a Test that asks
// again. The development sign-in holds no console role, so these are checked as the page computes them: no page, no API.
test("an agent's model is picked from its provider's ids, and the provider's answer is its status chip", () => {
  const models = { anthropic: ["claude-opus-5-5", "claude-sonnet-5-5"], groq: ["openai/gpt-oss-120b"], openai_compat: [] };
  expect(pickList(models, "anthropic")).toEqual(["claude-opus-5-5", "claude-sonnet-5-5"]);
  // a model saved before, outside the list, stays shown as it is; an empty list is typed
  expect(pickList(models, "groq", "openai/gpt-oss-20b")).toEqual(["openai/gpt-oss-120b", "openai/gpt-oss-20b"]);
  expect(pickList(models, "openai_compat", "x")).toEqual([]);
  expect(firstModel(models, "groq", "openai/gpt-oss-120b")).toBe("openai/gpt-oss-120b");
  expect(firstModel({ groq: ["llama"] }, "groq", "openai/gpt-oss-120b")).toBe("llama");
  const at = "2026-11-29T10:00:00+00:00";
  expect(checkChip({ ok: true, said: "the Claude API serves claude-opus-5-5", model: "claude-opus-5-5", at }))
    .toEqual({ label: "served", tone: "low" });
  expect(checkChip({ ok: false, said: "the Claude API does not serve 'claude-sonnet-5-55'", model: "claude-sonnet-5-55", at }))
    .toEqual({ label: "not served", tone: "high" });
  expect(checkChip({ ok: null, said: "not checked: no active key", model: "m", at })).toEqual({ label: "not checked", tone: "medium" });
  expect(checkChip(null)).toEqual({ label: "not checked yet", tone: "neutral" });
});

// The review of P21: once a key's Test listed any models, the select offered only those, so a model the provider serves
// but the list lacked (past the list's cut, or added since) could not be chosen. The list ends with "another model…",
// which switches the field to a typed id; the provider is asked about it on save.
test("an agent's model the list lacks can be typed through the list's last option", () => {
  const models = { groq: ["openai/gpt-oss-120b"], openai_compat: [] };
  expect(modelOptions(models, "groq")).toEqual(["openai/gpt-oss-120b", ANOTHER_MODEL]);
  expect(modelOptions(models, "groq", "x-ai/grok-5")).toEqual(["openai/gpt-oss-120b", "x-ai/grok-5", ANOTHER_MODEL]);
  expect(modelOptions(models, "openai_compat")).toEqual([]);              // typed from the start
  expect(models.groq).not.toContain(ANOTHER_MODEL);
});
