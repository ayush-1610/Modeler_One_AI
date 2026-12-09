// "What is modelled" in the Data room (T18b-1; parity v2 rows S5a to S5e): each row is set in the room's question section,
// stands after a reload, and is held by the brief (the same API Start writes to, no second path).
import { execFileSync } from "node:child_process";
import { join, resolve } from "node:path";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { AUTH } from "./fixtures/inputs";

async function room(request: APIRequestContext, page: Page, drug: string) {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: drug, extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from(`# Proposal\nPBPK modelling of ${drug}.`) } } });
  expect(made.ok()).toBeTruthy();
  const id = (await made.json()).data.project_id as string;
  await page.goto(`/projects/${id}/dataroom?section=question`);
  await expect(page.getByTestId("what-modelled")).toBeVisible();
  return id;
}

type Rec = { value: unknown; status: string };

async function held(request: APIRequestContext, id: string, path: string) {
  const got = await request.get(`/api/v1/projects/${id}/brief`, { headers: AUTH });
  const brief = (await got.json()).data.brief as { fields: Record<string, Rec>; groups: Record<string, Record<string, Rec>[]> };
  const m = /^(\w+)\[(\d+)\]\.(\w+)$/.exec(path);
  return m ? brief.groups[m[1]][Number(m[2])][m[3]] : brief.fields[path];
}

test("S5a: modality, PBPK model and site of action are set in the room", async ({ page, request }) => {
  const id = await room(request, page, "Gateamide");
  await page.getByTestId("pick-modality-small_molecule").click();
  await page.getByTestId("pick-pbpk_model-full").click();
  await page.getByTestId("pick-site_of_action-systemic").click();
  await expect(page.getByTestId("gate-product-line")).toContainText("full PBPK");
  await page.reload();
  await expect(page.getByTestId("gate-product-line")).toContainText("full PBPK");
  expect((await held(request, id, "drug.modality")).value).toBe("small_molecule");
  expect((await held(request, id, "scope.pbpk_model")).value).toBe("full");
  expect((await held(request, id, "scope.site_of_action")).value).toBe("systemic");
  await page.screenshot({ path: test.info().outputPath("what-modelled.png"), fullPage: true });
});

test("S5b: formulation types, and None: intravenous only", async ({ page, request }) => {
  const id = await room(request, page, "Formamide");
  await page.getByTestId("pick-formulation_types").getByLabel("immediate-release tablet").check();
  await expect(page.getByTestId("gate-formulation_types-state")).toHaveText("supported");
  await page.reload();
  await expect(page.getByTestId("pick-formulation_types").getByLabel("immediate-release tablet")).toBeChecked();
  expect(((await held(request, id, "scope.formulation_types")).value as string[])).toContain("ir_tablet");
  await page.getByTestId("formulation-none").click();
  await page.reload();
  await expect(page.getByTestId("formulation-none")).toBeChecked();
  expect((await held(request, id, "scope.formulation_types")).status).toBe("NOT_APPLICABLE");
});

test("S5c: a scenario's route, food state and dose, and Add a route", async ({ page, request }) => {
  const id = await room(request, page, "Routeamide");
  await page.getByTestId("route-add").click();
  await page.getByTestId("route-new").selectOption("oral");
  await expect(page.getByTestId("route-0")).toHaveValue("oral");
  await page.getByTestId("dose-0").fill("25");
  await page.getByTestId("dose-0").blur();
  await page.getByLabel("Food state of scenario 1").selectOption({ index: 1 });
  await page.getByTestId("route-add").click();
  await page.getByTestId("route-new").selectOption({ index: 1 });
  await expect(page.getByTestId("route-1")).not.toHaveValue("");
  await page.reload();
  await expect(page.getByTestId("route-0")).toHaveValue("oral");
  await expect(page.getByTestId("dose-0")).toHaveValue("25");
  await expect(page.getByTestId("route-1")).not.toHaveValue("");
  expect((await held(request, id, "scenarios[0].dose")).value).toBe(25);
  expect((await held(request, id, "scenarios[0].food_state")).value).toBeTruthy();
});

test("S5d: nonlinearity yes, no, not stated", async ({ page, request }) => {
  const id = await room(request, page, "Nonlinamide");
  await page.getByTestId("stated-scope.nonlinearity-yes").click();
  await page.reload();
  await expect(page.getByTestId("stated-scope.nonlinearity-yes")).toHaveAttribute("aria-pressed", "true");
  expect((await held(request, id, "scope.nonlinearity")).value).toBeTruthy();
  await page.getByTestId("stated-scope.nonlinearity-no").click();
  await page.reload();
  await expect(page.getByTestId("stated-scope.nonlinearity-no")).toHaveAttribute("aria-pressed", "true");
  expect((await held(request, id, "scope.nonlinearity")).status).toBe("NOT_APPLICABLE");
  await page.getByTestId("stated-scope.nonlinearity-not_stated").click();
  await page.reload();
  await expect(page.getByTestId("stated-scope.nonlinearity-not_stated")).toHaveAttribute("aria-pressed", "true");
});

test("S5e: enterohepatic recycling yes, no, not stated", async ({ page, request }) => {
  const id = await room(request, page, "Ehcamide");
  await page.getByTestId("stated-scope.ehc-yes").click();
  await page.reload();
  await expect(page.getByTestId("stated-scope.ehc-yes")).toHaveAttribute("aria-pressed", "true");
  expect((await held(request, id, "scope.ehc")).value).toBe(true);
  await page.getByTestId("stated-scope.ehc-no").click();
  await page.reload();
  await expect(page.getByTestId("stated-scope.ehc-no")).toHaveAttribute("aria-pressed", "true");
  expect((await held(request, id, "scope.ehc")).value).toBe(false);
  await page.getByTestId("stated-scope.ehc-not_stated").click();
  await page.reload();
  await expect(page.getByTestId("stated-scope.ehc-not_stated")).toHaveAttribute("aria-pressed", "true");
});

test("T55: an open question on drug.modality is shown and answerable in the room", async ({ page, request }) => {
  const id = await room(request, page, "Askamide");
  execFileSync("uv", ["run", "python", join(__dirname, "fixtures", "agent_question.py"), join(process.env.E2E_DATA_DIR!, "read-root"),
                      id, "drug.modality", "Is the drug a small molecule or a biologic?"], { cwd: resolve(__dirname, "../../..") });
  await page.reload();
  const asked = page.getByTestId("gate-modality").getByText("Is the drug a small molecule or a biologic?");
  await expect(asked).toBeVisible();
  await page.getByTestId("gate-modality").getByPlaceholder("The answer, or why it is acceptable").fill("A small molecule, per the proposal");
  await page.getByTestId("gate-modality").getByRole("button", { name: "Answer", exact: true }).click();
  await expect(asked).toHaveCount(0);
  await page.reload();
  await expect(asked).toHaveCount(0);
});
