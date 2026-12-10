// A project's records in the console (the redesign's slice 7): History in four tabs whose choice is in the address
// (the audit trail with its filter, the signatures given on the project's records (R-N09), every artifact's versions,
// what is out of date), the chain's state in the header and each chain named on Signatures (UX-07), an audit row opened on
// its before → after, a blinded study's value withheld there with its reason (D-15); and Agent activity (R-N05): each agent run on the project,
// opened on its steps. The agent run is seeded in the API's read root: software test data, no model called.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH, finishStart, projectWithInputs } from "./fixtures/inputs";

const PROPOSAL = "# Proposal\nPBPK model of Recordamide. Oral tablet, 50 mg, in healthy adults.";

function seedRun(projectId: string, runId: string) {
  const folder = join(process.env.E2E_DATA_DIR!, "read-root", "dev", "agent_runs", runId);
  mkdirSync(folder, { recursive: true });
  writeFileSync(join(folder, "run.json"), JSON.stringify({
    run_id: runId, tenant_id: "dev", project_id: projectId, agent: "A2-literature", started_by: "dev-user",
    provider: "nvidia", model: "nemotron", campaign_id: null, budget: { max_turns: 4 }, status: "COMPLETED",
    started_at: "2026-11-24T10:00:00+00:00", finished_at: "2026-11-24T10:03:20+00:00",
    input_tokens: 12400, output_tokens: 980, cost_usd: 0, summary: {}, proposals: [],
  }));
  const steps = [
    { type: "model_switch", turn: 1, from: "ollama/qwen", to: "nvidia/nemotron", why: "it is resting after a recent failure" },
    { type: "model_turn", turn: 1, model: "nemotron", content: "", tool_calls: [{ id: "c1", name: "search_europe_pmc", arguments: {} }] },
    { type: "tool_call_rejected", turn: 2, error: "fetch_page: the address is not one the search returned" },
    { type: "model_turn", turn: 2, model: "nemotron", content: "Nothing more to propose.", tool_calls: [] },
  ];
  writeFileSync(join(folder, "steps.jsonl"), steps.map((s, i) => JSON.stringify({
    seq: i + 1, kind: s.type, at: `2026-11-24T10:0${i}:00+00:00`, content: s, usage: {} })).join("\n") + "\n");
}

test("History in tabs with the signature register, and Agent activity with a run's steps", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Recordamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from(PROPOSAL) } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  // a signature on one of the project's records, through the API (the DEV sign-in carries a fresh step-up)
  const signed = await request.post(`/api/v1/projects/${projectId}/signatures`, { headers: AUTH, data: {
    meaning: "Reviewed", record_type: "test-record", record_id: `${projectId}/records-e2e`, record_sha256: "a".repeat(64) } });
  expect(signed.ok(), await signed.text()).toBeTruthy();
  const signatureId = (await signed.json()).signature_id as string;
  seedRun(projectId, "ar_recordse2e01");

  // History: the audit trail by default, the chain's state in the header, a filter over the events
  await page.goto(`/projects/${projectId}/history`);
  await expect(page.getByTestId("history-chain")).toHaveText("hash chain verifies");
  await expect(page.getByTestId("history-tab-audit")).toHaveAttribute("aria-current", "page");
  const audit = page.getByTestId("audit-table");
  await expect(audit).toContainText("signature.create");
  await page.getByTestId("audit-filter").fill("signature.create");
  await expect(audit.locator("tbody tr")).toHaveCount(1);
  // the event reads as a sentence (UX-14), its raw record one click away
  const signedRow = audit.locator("tbody tr").first();
  await expect(signedRow.locator("[data-testid^='audit-said-']")).toHaveText(/ signed the test record \(records-e2e\)$/);
  await signedRow.getByText("Raw record").click();
  await expect(signedRow.locator("[data-testid^='audit-raw-']")).toContainText(`test-record:records-e2e`);
  // an audit row opens on its before → after (UX-07): the signature's fields as it recorded them
  await signedRow.getByText("before → after").click();
  const change = signedRow.locator("[data-testid^='audit-change-']");
  await expect(change.locator("dt", { hasText: "meaning" })).toBeVisible();
  await expect(change).toContainText("Reviewed");
  await expect(change).toContainText("a".repeat(64));

  // the signatures given on the project's records
  await page.getByTestId("history-tab-signatures").click();
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/history\\?tab=signatures$`));
  const signature = page.getByTestId(`signature-${signatureId}`);
  await expect(signature).toContainText("Reviewed");
  await expect(signature).toContainText(`${projectId}/records-e2e`);
  await expect(signature).toContainText("aaaaaaaaaaaa…");
  // each chain the tab reads, named, with whether it verifies (UX-07)
  const chains = page.getByTestId("signature-chain");
  await expect(chains.getByTestId("chain-signatures")).toHaveText("Signatures: chain verifies");
  await expect(chains.getByTestId("chain-audit")).toHaveText("Audit trail: chain verifies");

  // every artifact's versions, one opened on its changes; and what is out of date
  await page.getByTestId("history-tab-versions").click();
  // what each version was made from (UX-07), as the API records it (`derived_from`); the page claims that every output
  // names its inputs only when every version does (the uploaded proposal is made from nothing, so here it does not)
  type Ref = { kind: string; id: string; version: number };
  const listed = (await (await request.get(`/api/v1/projects/${projectId}/artifacts`, { headers: AUTH })).json())
    .data.artifacts as { kind: string; id: string; derived_from: Ref[] }[];
  const artifacts = page.getByTestId("history-artifacts");
  await expect(artifacts.getByRole("columnheader", { name: "Made from" })).toBeVisible();
  const brief = listed.find((a) => a.kind === "brief" && a.id === "main")!;
  expect(brief.derived_from.length).toBeGreaterThan(0);
  const [first] = brief.derived_from;
  await expect(artifacts.getByTestId("made-from-brief/main").getByRole("link", { name: `${first.kind}/${first.id}@v${first.version}` }))
    .toBeVisible();
  const source = listed.find((a) => a.derived_from.length === 0)!;
  await expect(artifacts.getByTestId(`made-from-${source.kind}/${source.id}`)).toHaveText("nothing recorded");
  await expect(page.getByTestId("history-claim")).toHaveCount(0);
  await artifacts.getByRole("link", { name: "brief/main", exact: true }).click();
  await expect(page.getByTestId("history-versions")).toContainText("v1");
  await expect(page.getByTestId("history-tab-versions")).toHaveAttribute("aria-current", "page");
  await page.getByTestId("history-tab-stale").click();
  await expect(page.getByTestId("history-stale")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("history.png"), fullPage: true });

  // Agent activity, from the side navigation: the seeded run, its fallback and its refused call
  await page.getByTestId("nav-agent-activity").click();
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/agent-activity$`));
  const row = page.getByTestId("agent-run-ar_recordse2e01");
  await expect(row).toContainText("A2 · searches the literature");
  await expect(row).toContainText("nemotron");
  await expect(row.getByTestId("agent-run-fallback-ar_recordse2e01")).toHaveText("after ollama/qwen");
  await expect(row).toContainText("3 min 20 s");
  await expect(row).toContainText("12k / 980");
  await page.screenshot({ path: test.info().outputPath("agent-activity.png"), fullPage: true });
  await row.getByRole("link", { name: "A2 · searches the literature" }).click();
  await expect(page.getByTestId("agent-run-facts")).toContainText("nvidia / nemotron");
  const steps = page.getByTestId("run-steps");
  await expect(steps.getByTestId("run-step-1")).toContainText("ollama/qwen → nvidia/nemotron");
  await expect(steps.getByTestId("run-step-2")).toContainText("calls search_europe_pmc");
  await expect(steps.getByTestId("run-step-3")).toContainText("a tool call refused");
  await expect(steps.getByTestId("run-step-4")).toContainText("Nothing more to propose.");
});

test("a blinded study's value is withheld in the audit trail's before → after, with its reason (D-15)", async ({ page, request }) => {
  const projectId = await projectWithInputs(request, "Blindrecordamide", [
    { study_id: "iv-100", route: "iv_infusion", dose_mg: 100 }, { study_id: "po-10", route: "oral", dose_mg: 10 },
    { study_id: "po-50", route: "oral", dose_mg: 50 }, { study_id: "po-100", route: "oral", dose_mg: 100 },
  ]);
  const on = await request.put(`/api/v1/projects/${projectId}/blinding`, { headers: AUTH,
    data: { on: true, reason: "ICH M15 §4.1: the plan is fixed before the external data are seen" } });
  expect(on.ok(), await on.text()).toBeTruthy();
  const blinded = (await on.json()).data.blinded as string[];
  expect(blinded.length).toBeGreaterThan(0);
  const study = blinded[0];
  // a person enters a blinded study's value in the Data room: the audit event's after holds the number (made-up data)
  const entered = await request.post(`/api/v1/projects/${projectId}/dataroom/entered`, { headers: AUTH, data: {
    key: `study.${study}.n_completed`, label: "completers", value: 731, unit: "", reason: "731 completed, Table 2" } });
  expect(entered.ok(), await entered.text()).toBeTruthy();

  await page.goto(`/projects/${projectId}/history`);
  const audit = page.getByTestId("audit-table");
  await page.getByTestId("audit-filter").fill("dataroom.enter");
  const row = audit.locator("tbody tr");
  await expect(row).toHaveCount(1);
  // its sentence names who entered which value, never the value (D-15)
  await expect(row.locator("[data-testid^='audit-said-']")).toContainText(`entered a value in the Data room (study.${study}.n_completed)`);
  await row.getByText("before → after").click();
  const withheld = row.locator("[data-testid^='audit-withheld-']");
  await expect(withheld).toContainText(`withheld (blinded): it names study ${study}, blinded until the plan is signed (D-15)`);
  // the number appears nowhere on the row: not in the diff, not in the reason
  await expect(row).not.toContainText("731");
  await expect(row).toContainText("••• completed, Table •");
  await page.screenshot({ path: test.info().outputPath("history-blinded.png"), fullPage: true });
});
