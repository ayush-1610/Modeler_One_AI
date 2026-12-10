// The platform owner's console (docs/plans/2026-11-10-admin-console.md) is for the realm role modeler-admin only. The
// development sign-in does not hold it, so it sees no link to the console and, at every console address, the app's own
// 404 — not the console's head, its tabs or a refusal naming the role — so the console is not disclosed. The API's 403
// is unchanged and is checked in services/api/tests/test_admin_api.py, with the console's own answers.
// (Changed 2026-11-11, audit item 12: this test used to expect the "platform's owner only" refusal card, which is gone.)
import { expect, test } from "@playwright/test";
import { attentionItems, companyTab, engineAttention, usageBy, withQuery } from "../lib/admin-console";
import { ANOTHER_MODEL, checkChip, firstModel, modelOptions, pickList } from "../lib/agent-models";
import { confirmButton, openerAttrs, REASON_LABEL } from "../components/admin/Confirm";
import { personActions } from "../components/admin/People";
import { keyActions } from "../components/admin/ProviderKeys";
import { cloudServices, filesGoConsequence, giveProjectsConsequence, makeActiveConsequence, switchAllConsequence }
  from "../lib/admin-consequence";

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

// The console refinement (docs/admin-transformation/DESIGN.md): a company's tab and the usage grouping come from the
// address, and an unknown value falls back to the default rather than a missing page.
test("the console's tabs and groupings are read from the address, an unknown one falling back", () => {
  expect(companyTab("people")).toBe("people");
  expect(companyTab("settings")).toBe("settings");
  expect(companyTab("x")).toBe("overview");
  expect(companyTab(undefined)).toBe("overview");
  expect(usageBy("day")).toBe("day");
  expect(usageBy("nope")).toBe("agent");
  expect(usageBy(undefined)).toBe("agent");
  // the costs switch keeps the page's other choices; an empty one is left out
  expect(withQuery("/admin/usage", { by: "day", since: undefined, tenant_id: "", priced_as: "claude-opus-5-5" }))
    .toBe("/admin/usage?by=day&priced_as=claude-opus-5-5");
  expect(withQuery("/admin", {})).toBe("/admin");
});

// The overview's "Needs attention": what the console's own reads already say is wrong, each linked to the page that
// fixes it; nothing when all is well.
test("the console's overview lists what needs attention from the reads it already has", () => {
  const key = (provider: string, state: string, test_ok: boolean | null = true) => ({ provider, state, test_ok });
  const healthy = { agents: { enabled: true, problem: null }, store: true, oidc: true,
                    keys: { master_key: true, master_problem: null, keys: [key("anthropic", "active"), key("keycloak", "active")] } };
  expect(attentionItems(healthy)).toEqual([]);

  const broken = attentionItems({ agents: { enabled: false, problem: "MODELER_LLM_PROVIDER not set" }, store: true, oidc: true,
                                  keys: { master_key: false, master_problem: null, keys: [] } });
  expect(broken.map((a) => a.id)).toEqual(["master-key", "no-ai-key", "agents-off", "keycloak"]);
  expect(broken.find((a) => a.id === "agents-off")).toMatchObject({ tone: "warn", href: "/admin/models" });
  expect(broken.find((a) => a.id === "agents-off")?.text).toContain("MODELER_LLM_PROVIDER not set");
  // the API's own words already say the agents are off: said once, not twice
  const said = attentionItems({ ...healthy, agents: { enabled: false, problem: "agents are off (MODELER_LLM_PROVIDER not set)" } });
  expect(said[0].text).toBe("Agents are off (MODELER_LLM_PROVIDER not set).");
  expect(attentionItems({ ...healthy, agents: { enabled: false, problem: null } })[0].text).toBe("The agents are off.");
  // the master key's problem in the API's words, as a sentence
  expect(attentionItems({ ...healthy, keys: { ...healthy.keys, master_key: false, master_problem: "no master key: set it" } })[0].text)
    .toBe("No master key: set it.");
  expect(broken.find((a) => a.id === "master-key")).toMatchObject({ tone: "err", href: "/admin/keys" });
  expect(broken.find((a) => a.id === "keycloak")).toMatchObject({ href: "/admin/people" });

  // a Keycloak key alone is not an AI service's key; the development sign-in needs no Keycloak connection
  const onlyKeycloak = attentionItems({ ...healthy, agents: { enabled: false, problem: null }, oidc: false,
                                       keys: { ...healthy.keys, keys: [key("keycloak", "active")] } });
  expect(onlyKeycloak.map((a) => a.id)).toEqual(["no-ai-key", "agents-off"]);
  // agents that run from the server's environment (MODELER_LLM_PROVIDER and its key) need no stored key
  const fromEnvironment = attentionItems({ ...healthy, keys: { ...healthy.keys, keys: [key("keycloak", "active")] } });
  expect(fromEnvironment).toEqual([]);
  // an active key whose last test failed; a retired one that failed is not counted
  const failed = attentionItems({ ...healthy, keys: { ...healthy.keys, keys: [key("anthropic", "active", false), key("groq", "retired", false), key("keycloak", "active")] } });
  expect(failed.map((a) => a.id)).toEqual(["key-test-failed"]);
  expect(attentionItems({ ...healthy, store: false }).map((a) => a.id)).toEqual(["store"]);
  // a read that failed adds nothing (the page shows that read's own problem)
  expect(attentionItems({ agents: null, store: null, keys: null, oidc: false })).toEqual([]);

  expect(engineAttention({ reachable: false, kind: "pksim" })).toMatchObject({ id: "engine", tone: "err", href: "/admin/system" });
  expect(engineAttention({ reachable: true, kind: "software-fixture" })).toMatchObject({ tone: "warn" });
  expect(engineAttention({ reachable: true, kind: "software-fixture" })?.text).toContain("never PBPK results");
  expect(engineAttention({ reachable: true, kind: "unknown" })).toMatchObject({ tone: "warn" });
  expect(engineAttention({ reachable: true, kind: "pksim" })).toBeNull();
  expect(engineAttention(null)).toBeNull();
});

// H1 plan Task 15 (UX-18): a console action's confirming dialog can be drawn as a danger and ask for the reason inside
// it. A caller that gives neither keeps the dialog it had (the page's primary, never disabled); a danger draws the
// confirming button in the failure tokens; a reason asked for and not yet typed (spaces are none) disables Confirm.
test("a confirming dialog is a danger only when asked, and holds Confirm until its reason is typed", () => {
  expect(confirmButton()).toEqual({ className: "btn primary", disabled: false });
  expect(confirmButton("danger")).toEqual({ className: "btn danger", disabled: false });
  expect(confirmButton(undefined, { value: "" })).toEqual({ className: "btn primary", disabled: true });
  expect(confirmButton("danger", { value: "" })).toEqual({ className: "btn danger", disabled: true });
  expect(confirmButton("danger", { value: "   " }).disabled).toBe(true);
  expect(confirmButton("danger", { value: "left the company" })).toEqual({ className: "btn danger", disabled: false });
  // the field's name says the reason is kept, and holds the visible "Why"
  expect(REASON_LABEL.startsWith("Why")).toBe(true);
  expect(REASON_LABEL).toContain("audit trail");
});

// H1 plan Task 16 (UX-19, the audit's A02): each high-consequence action's dialog says its scope before anything is sent:
// which key is retired, how many agents move and where their client files go, which company's files, whose projects and
// whether the owner changes.
test("a high-consequence action's dialog names its scope and where client files go", () => {
  // making a key active retires the service's active key, by name, or says none is
  expect(makeActiveConsequence("Nov 2026 rotation")).toContain("Every agent that runs on this service uses this key");
  expect(makeActiveConsequence("Nov 2026 rotation")).toContain("The key active now, Nov 2026 rotation, is retired");
  expect(makeActiveConsequence(null)).toContain("none is retired");
  expect(makeActiveConsequence(null)).not.toContain("is retired at");

  // the in-house model and "off" keep client files here; every other provider is a cloud service, named once
  const names: Record<string, string> = { bedrock: "Claude on Amazon Bedrock", groq: "gpt-oss-120b on GroqCloud", nvidia: "NVIDIA API catalog" };
  const label = (p: string) => names[p] ?? p;
  expect(cloudServices(["litellm", "off"], label)).toEqual([]);
  expect(cloudServices(["nvidia", "groq", "nvidia", "litellm"], label)).toEqual(["NVIDIA API catalog", "gpt-oss-120b on GroqCloud"]);

  // agents moved: how many, and the cloud services their files reach only with a company's recorded permission
  expect(switchAllConsequence(10, [])).toBe("All 10 agents run on it from their next run, and the client files they read stay on your server.");
  const cloud = switchAllConsequence(10, ["NVIDIA API catalog", "gpt-oss-120b on GroqCloud"]);
  expect(cloud).toContain("All 10 agents run on it from their next run.");
  expect(cloud).toContain("go to NVIDIA API catalog and gpt-oss-120b on GroqCloud");
  expect(cloud).toContain("recorded its client's written permission");
  expect(cloud).toContain("any other company's files stay on your server");
  expect(switchAllConsequence(1, ["Claude on Amazon Bedrock"]))
    .toMatch(/^The agent runs on it from its next run\. Client files it reads go to Claude on Amazon Bedrock/);
  expect(switchAllConsequence(3, ["a", "b", "c"])).toContain("go to a, b and c,");

  // where a company's files may go: every person and project, in-house only or the services named
  expect(filesGoConsequence([])).toContain("In-house only, for every person and project of this company");
  expect(filesGoConsequence([])).toContain("sent to no cloud service");
  const go = filesGoConsequence(["GroqCloud"]);
  expect(go).toContain("For every person and project of this company");
  expect(go).toContain("may be sent to GroqCloud, each on the client's written permission named here");

  // giving projects: whose, how many, and whether the owner changes
  expect(giveProjectsConsequence("Ana", { name: "Dev User", projects: 3 }, false))
    .toBe("Ana becomes a member of Dev User's 3 projects, to read them (a reviewer among them can still sign). No owner changes.");
  expect(giveProjectsConsequence("Ana", { name: "Dev User", projects: 1 }, true)).toContain("Dev User's 1 project,");
  expect(giveProjectsConsequence("Ana", null, true)).toBe(
    "Ana becomes a member and the owner of every project of this company, in place of each one's owner now: the only one who changes it.");
});

// H1 plan Task 18 (UX-21; the audit's C29, A07, proposal P4): the console's settings read as current → change → history,
// and what they say comes from the API's answer, never a figure or a claim the page assumed. The helpers are required in
// each test (a dynamic import skips the spec's transform), not imported at the top, so this block stays apart from the
// file's other changes.
test("a setting says what the API reports: the models' marks, the keys missing, the failover list", async () => {
  const { capabilitiesSentence, chainSentence, noKeySentence } = require("../components/admin/AgentModels") as typeof import("../components/admin/AgentModels");
  const qwen = { id: "qwen-coder", label: "Qwen Coder", provider: "litellm", tools: true, reads_scans: false, has_active_key: true };
  const claude = { id: "claude", label: "Claude", provider: "bedrock", tools: true, reads_scans: true, has_active_key: false };
  const plain = { id: "plain", label: "Plain", provider: "openai_compat", tools: false, reads_scans: false, has_active_key: false };

  // "tools ✓" only where the model's `tools` says so: a model that calls none is named
  expect(capabilitiesSentence([qwen, claude])).toBe(
    "Every one-click model calls tools; only Claude reads a scanned page itself (the others read its OCR text).");
  expect(capabilitiesSentence([qwen, claude, plain])).toContain("Plain calls no tools;");
  expect(capabilitiesSentence([qwen, claude, plain])).not.toContain("Every one-click model calls tools");
  expect(capabilitiesSentence([qwen])).toContain("none reads a scanned page itself");
  expect(capabilitiesSentence([claude])).toContain("every one reads a scanned page itself");
  expect(capabilitiesSentence([])).toBe("");

  // one banner for the models whose provider has no active key, each provider named once; none when all have one
  const providers: Record<string, string> = { bedrock: "Claude on Amazon Bedrock", openai_compat: "Another service" };
  const label = (p: string) => providers[p] ?? p;
  expect(noKeySentence([qwen], label)).toBeNull();
  expect(noKeySentence([qwen, claude, plain, { ...claude, id: "claude-2", label: "Claude 2" }], label)).toBe(
    "No active key for Claude on Amazon Bedrock and Another service: Claude, Plain and Claude 2 cannot be chosen until one is added.");

  // the failover list in one sentence: in order, a model with no key named as skipped, or none listed
  const byId: Record<string, typeof qwen> = { "qwen-coder": qwen, claude };
  const name = (id: string) => byId[id]?.label ?? id;
  const key = (id: string) => byId[id]?.has_active_key ?? false;
  expect(chainSentence([], name, key)).toBe("No model is listed: an agent whose model cannot answer stops and says why.");
  expect(chainSentence(["qwen-coder"], name, key)).toBe("An agent whose model cannot answer goes on with Qwen Coder, in that order.");
  expect(chainSentence(["qwen-coder", "claude"], name, key)).toBe(
    "An agent whose model cannot answer goes on with Qwen Coder and Claude, in that order. Claude has no active key and is skipped.");
});

test("a limit warns at the API's warn_at, and a client permission shows where it stands, an ended one too", async () => {
  const { warnedAt } = require("../components/admin/AdminParts") as typeof import("../components/admin/AdminParts");
  const { grantState } = require("../components/admin/FilesGo") as typeof import("../components/admin/FilesGo");
  // the share the API returns, never a fixed 80 %; without it (the overview), no figure at all
  expect(warnedAt(0.8)).toBe("at 80 % of a limit and when it is reached");
  expect(warnedAt(0.75)).toBe("at 75 % of a limit and when it is reached");
  expect(warnedAt(undefined)).toBe("as the use nears a limit and when it is reached");
  expect(warnedAt(null)).not.toMatch(/\d/);

  // from the API's in_force: in force (until its end, or none), ended (its end passed), or set aside (in-house only)
  expect(grantState({ in_force: true, expires: "2027-01-31" }, false)).toEqual({ word: "in force until 2027-01-31", tone: "low" });
  expect(grantState({ in_force: true, expires: "" }, false)).toEqual({ word: "in force, no end date", tone: "low" });
  expect(grantState({ in_force: false, expires: "2026-11-30" }, false)).toEqual({ word: "ended 2026-11-30", tone: "high" });
  expect(grantState({ in_force: false, expires: "" }, false).word).toBe("not in force");
  expect(grantState({ in_force: false, expires: "2027-01-31" }, true)).toEqual({ word: "not used: in-house only", tone: "neutral" });
});

// H1 plan Task 17 (UX-20, the audit's C27): a person and a key are rows that open the kit's side panel. Every action the
// row offered before is in the panel (the preservation list): a person's Save and, when disabled, Enable as routine
// changes; Disable, Reset authenticator and New password in the danger section. A key's Test, and Make active while new,
// as routine; Retire as the danger; nothing for a retired key. The danger section's actions are confirmed as dangers with
// their reason in the dialog (checked in the browser on the admin harness: the console needs a role the e2e sign-in lacks).
test("a person's and a key's panel keeps every action of its row, the danger ones last", () => {
  expect(personActions(true)).toEqual({ routine: ["save"], danger: ["disable", "totp", "password"] });
  expect(personActions(false)).toEqual({ routine: ["save", "enable"], danger: ["totp", "password"] });
  expect(keyActions("new")).toEqual({ routine: ["test", "activate"], danger: ["retire"] });
  expect(keyActions("active")).toEqual({ routine: ["test"], danger: ["retire"] });
  expect(keyActions("retired")).toEqual({ routine: [], danger: [] });
});

// UX-19's parked gap, fixed in UX-20: a confirmed choice drawn as a button (a one-click model, a preset) keeps its
// aria-pressed and its tooltip; a caller that gives neither gets the button it had, with no empty attribute.
test("a confirmed choice's button keeps aria-pressed and its tooltip, and gains nothing when given neither", () => {
  expect(openerAttrs()).toEqual({});
  expect(openerAttrs(false, "qwen-coder, effort low")).toEqual({ "aria-pressed": false, title: "qwen-coder, effort low" });
  expect(openerAttrs(true)).toEqual({ "aria-pressed": true });
  expect(openerAttrs(undefined, "")).toEqual({});
});
