// The intestinal permeability PK-Sim calculates (T34, T3-S17): "not yet run" before a simulation, then the number the
// engine read back from the model PK-Sim built, with its unit and MS-01 §2.2's default bounds check. The campaign is
// seeded in the API's read root with the engine output recorded on PK-Sim 12.3.173 (2026-12-08), taken from the file
// as written, as a finished campaign (so no list of running work counts it) (services/orchestrator/tests/fixtures/engine/read-parameters-2026-12-08); the project is the made-up
// Exampleamide, so the number checks the page, never the compound.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const RECORDED = resolve(__dirname, "../../../services/orchestrator/tests/fixtures/engine/read-parameters-2026-12-08");
const PATH = "Example-A|Specific intestinal permeability (transcellular)";

function upsert(file: string, row: Record<string, unknown>) {
  let rows: Record<string, unknown>[] = [];
  try { rows = JSON.parse(readFileSync(file, "utf-8")).campaigns ?? []; } catch { /* first row */ }
  writeFileSync(file, JSON.stringify({ campaigns: [...rows.filter((r) => r.id !== row.id), row] }));
}

test("the calculated permeability: not yet run, then PK-Sim's number with the MS-01 check", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 50 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  expect((await request.post(`/api/v1/projects/${projectId}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();

  await page.goto(`/projects/${projectId}/inputs?tab=compound`);
  const perm = page.getByTestId("block-Permeability and absorption").getByTestId("record-perm.intestinal");
  await expect(perm.getByTestId("calculated-perm.intestinal")).toHaveText("calculated by PK-Sim");
  await expect(perm.getByTestId("calculated-value-perm.intestinal")).toHaveText("not yet run");

  // a campaign round of this project read it back (the runner's engineValues), from the recorded engine output
  const read = JSON.parse(readFileSync(join(RECORDED, "calculated.parameters.json"), "utf-8"));
  const simulations = Object.fromEntries(Object.entries(read).map(([sim, v]) => [sim, (v as Record<string, { value: number }>)[PATH].value]));
  const root = join(process.env.E2E_DATA_DIR!, "read-root", "dev");
  mkdirSync(root, { recursive: true });
  upsert(join(root, "campaigns.json"), {
    id: `camp-perm-${projectId}`, project: projectId, compound: "Exampleamide", question: "q", modelRisk: "medium",
    budgetSeconds: 3600, elapsedSeconds: 60, currentStage: "S1", status: "COMPLETED", stages: [],
    engineValues: { "perm.intestinal": { value: read.PO[PATH].value, unit: read.PO[PATH].unit, simulations, path: PATH, missing: [],
                                         basis: {}, stage: "S1", round: 1, engine: "pksim" } },
  });
  await page.reload();
  await expect(perm.getByTestId("calculated-value-perm.intestinal")).toHaveText("0.000175358 cm/min");
  await expect(perm.getByTestId("calculated-check-perm.intestinal")).toContainText("within [1e-7, 0.01] cm/min");
  await expect(perm.getByTestId("calculated-check-perm.intestinal")).toContainText(`campaign camp-perm-${projectId}, S1 round 1`);
  await perm.screenshot({ path: test.info().outputPath("calculated-permeability.png") });
});
