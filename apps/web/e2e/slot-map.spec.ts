// The gap view (task T10): the Data room's "Model inputs by building block" lists every PK-Sim input slot, and a CPF
// with no intestinal permeability shows that slot empty, in red. Software test data (a made-up compound), no LLM.
import { execFileSync } from "node:child_process";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");

test("a CPF with no intestinal permeability shows that slot empty and red", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 100 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  await finishStart(request, projectId);
  execFileSync("uv", ["run", "python", resolve(__dirname, "fixtures/slots_cpf.py"), join(process.env.E2E_DATA_DIR!, "read-root"), projectId], { cwd: REPO });

  await page.goto(`/projects/${projectId}/dataroom?section=slots`);
  await expect(page.getByTestId("section-slots")).toBeVisible();
  const gap = page.getByTestId("slot-gap-compound.intestinal_permeability");
  await expect(gap).toContainText(/intestinal permeability.* · empty/i);
  await expect(page.getByTestId("slot-state-compound.intestinal_permeability")).toHaveAttribute("data-status", "missing");
  await expect(page.getByTestId("slot-state-compound.molecular_weight")).toHaveAttribute("data-status", "matched");
  await expect(page.getByTestId("slot-state-compound.fraction_unbound")).toHaveAttribute("data-status", "assumed");
  // T51: the routes the gate reads, and a study-level slot read from the arm's study record
  await expect(page.getByTestId("slot-routes")).toContainText("oral (study records)");
  await expect(page.getByTestId("slot-arms-administration.dose")).toContainText("po-100: 100 mg");
  await expect(page.getByTestId("rail-slots")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("slot-map.png"), fullPage: true });
});
