// UX-03 Q6: before Inputs' Simulation settings tab (IN-74..IN-77) may go, a `sim.*` value must be addable in the Data
// room's settings section (parity v2 I8, moved there by T18c: `dataroom/PreSend.tsx` `SimSettings`, the same rows and the
// same "Add a value" form as Inputs). The only `sim.*` rows a project holds are those a published OSP model brings in
// (`modeler_project.inputs.tab_of`: the registry's model ids hold no `sim.*` id), so the project takes the published
// Dapagliflozin model, as published-model.spec.ts does. Software check of the pipeline: no PK-Sim run here.
//
// Result on 2026-12-10 (UX-03): it FAILS. The room's settings section shows the published model's `sim.*` rows, but "Add a
// value" on one says "This input has no item on the data checklist to file a value under": no item of the data plan owns
// a `sim.*` id (`inputs_view._requirement_of`), so the row's `req_id` is null and no field is offered. Inputs' Settings tab
// draws the same rows with the same form, so IN-74..IN-77 stay (the owner's condition, Q6). The test says so where it
// stops (`test.fixme`, with the reason the page gives, after every step before it has passed); once a `sim.*` value can
// be filed, it runs to the end and proves the add, and the tab may go.
import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

type Row = { id: string; tab: string; req_id: string | null };

test("Q6: a sim.* value is added in the room's settings section and recorded", async ({ page, request }) => {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Dapagliflozin", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral 10 mg, healthy adults.") } } });
  expect(made.ok(), await made.text()).toBeTruthy();
  const id = (await made.json()).data.project_id as string;
  await finishStart(request, id);
  expect((await request.post(`/api/v1/projects/${id}/requirements:derive`, { headers: AUTH })).ok()).toBeTruthy();
  const took = await request.post(`/api/v1/projects/${id}/evidence:published-model`, { headers: AUTH,
    data: { template_id: "dapagliflozin-osp" } });
  expect(took.ok(), await took.text()).toBeTruthy();
  expect((await request.post(`/api/v1/projects/${id}/inputs:assemble`, { headers: AUTH })).ok()).toBeTruthy();
  const rows = async () => (await (await request.get(`/api/v1/projects/${id}/inputs`, { headers: AUTH })).json()).data.compound as Row[];
  const sim = (await rows()).find((r) => r.tab === "settings" && r.id.startsWith("sim."));
  expect(sim, "the published model brings a sim.* row onto the settings").toBeDefined();
  const evidence = async () => ((await (await request.get(`/api/v1/projects/${id}/evidence`, { headers: AUTH })).json()).data.evidence as
    { target: string; source_type: string }[]).filter((e) => e.target === sim!.id && e.source_type === "ASSUMPTION").length;
  const before = await evidence();

  await page.goto(`/projects/${id}/dataroom?section=settings`);
  const settings = page.getByTestId("sim-settings");
  await expect(settings).toBeVisible();
  const row = settings.getByTestId(`record-${sim!.id}`);
  await expect(row).toBeVisible();
  await row.getByTestId(`add-open-${sim!.id}`).click();
  await expect(row.getByTestId(`add-open-${sim!.id}`)).toHaveAttribute("aria-expanded", "true");
  const form = row.getByTestId(`add-${sim!.id}`);
  // the form takes the value only where the row's data-checklist item files it; a row with none says so, offers no field
  if (!sim!.req_id) {
    await expect(row).toContainText("This input has no item on the data checklist to file a value under.");
    await expect(form).toHaveCount(0);
    await page.screenshot({ path: test.info().outputPath("room-sim-value-gap.png"), fullPage: true });
    test.fixme(true, "UX-03 Q6: no data-checklist item files a sim.* value, so none can be added in the room (nor on Inputs)");
  }
  await expect(form.getByLabel(`value for ${sim!.id}`)).toBeVisible();
  await form.getByLabel(`value for ${sim!.id}`).fill("2");
  await form.getByLabel(`source type for ${sim!.id}`).selectOption("ASSUMPTION");
  await form.getByRole("button", { name: "Add", exact: true }).click();
  await expect.poll(evidence).toBe(before + 1);
  await page.screenshot({ path: test.info().outputPath("room-sim-value.png"), fullPage: true });
});
