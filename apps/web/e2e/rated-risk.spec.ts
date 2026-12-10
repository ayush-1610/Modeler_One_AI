// The risk a person rated (UX-04, H1 plan Task 1, audit R01): a project shows the highest ICH M15 model risk a person
// rated, or "not rated", and never `ProjectRecord.risk`, which the API fills with "medium" when no one rated it
// (write_api.py). Since T18b-3 the tier is rated in the Data room's question section and held by the brief
// (`acceptance.tier`); that rating does not reach `GET /projects`' `questions[].modelRisk` (back-end I-1), so only the
// project's header, which reads the brief, shows it. The pure tests run without a server.
import { expect, test } from "@playwright/test";

import { briefRisk, headerRisk, highestRisk, ratedRisk } from "../lib/rated-risk";
import { AUTH } from "./fixtures/inputs";

test.describe("ratedRisk (pure)", () => {
  test("the highest of the questions' ratings, null when none", () => {
    expect(ratedRisk({ questions: [] })).toBeNull();
    expect(ratedRisk({ questions: [{ modelRisk: "low" }, { modelRisk: "high" }] })).toBe("high");
    expect(ratedRisk({ questions: [{ modelRisk: "medium" }, { modelRisk: "low" }] })).toBe("medium");
    expect(ratedRisk({ questions: [{ modelRisk: null }] })).toBeNull();
    expect(ratedRisk({ questions: undefined })).toBeNull();
    expect(ratedRisk({ questions: [{ modelRisk: "unknown" }, {}] })).toBeNull();
  });

  test("never reads the API's assumed risk", () => {
    expect(ratedRisk({ risk: "medium", questions: [] } as { questions: [] })).toBeNull();
  });

  test("the brief's tier counts only when a person set or confirmed it", () => {
    const brief = (value: unknown, status: string) => ({ brief: { fields: { "acceptance.tier": { value, status } } } });
    expect(briefRisk(brief("high", "EDITED"))).toBe("high");
    expect(briefRisk(brief("low", "CONFIRMED"))).toBe("low");
    expect(briefRisk(brief("medium", "MISSING"))).toBeNull();
    expect(briefRisk(brief(null, "EDITED"))).toBeNull();
    expect(briefRisk({ brief: { fields: {} } })).toBeNull();
    expect(briefRisk(null)).toBeNull();
  });

  test("the highest of several sources, null when none rated", () => {
    expect(highestRisk("low", null, "medium")).toBe("medium");
    expect(highestRisk(null, null)).toBeNull();
    expect(highestRisk()).toBeNull();
  });

  test("the header: the brief's tier or a question's, whichever is higher; a failed brief read is named", () => {
    const brief = { brief: { fields: { "acceptance.tier": { value: "medium", status: "EDITED" } } } };
    const read = (data: typeof brief | null, problem: string | null, notFound = false) => ({ data, problem, notFound });
    expect(headerRisk(read(brief, null), { questions: [{ modelRisk: "low" }] })).toEqual({ tier: "medium", problem: null });
    expect(headerRisk(read(brief, null), { questions: [{ modelRisk: "high" }] })).toEqual({ tier: "high", problem: null });
    // a project made with a rated question and no brief yet (404)
    expect(headerRisk(read(null, "no brief yet", true), { questions: [{ modelRisk: "low" }] })).toEqual({ tier: "low", problem: null });
    expect(headerRisk(read(null, "no brief yet", true), { questions: [] })).toEqual({ tier: null, problem: null });
    expect(headerRisk(read(null, "API unreachable"), { questions: [{ modelRisk: "low" }] })).toEqual({ tier: null, problem: "API unreachable" });
  });
});

test("the project's header shows the tier rated in the Data room, and \"not rated\" before", async ({ page, request }) => {
  const made = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Ratedamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nDose selection support.") } } });
  expect(made.ok(), await made.text()).toBeTruthy();
  const id = (await made.json()).data.project_id as string;
  // the API's record carries its assumed "medium"; no one has rated the project yet
  const record = await request.get(`/api/v1/projects/${id}`, { headers: AUTH });
  expect((await record.json()).data.risk).toBe("medium");

  await page.goto(`/projects/${id}`);
  await expect(page.getByTestId("overview-risk")).toHaveText("not rated");
  await page.goto(`/projects/${id}/campaigns`);
  await expect(page.getByTestId("run-risk")).toHaveText("not rated");

  // rated in the Data room's question section, as a person does it (T18b-3)
  await page.goto(`/projects/${id}/dataroom?section=question`);
  await page.getByTestId("risk-influence-medium").click();
  await page.getByTestId("risk-consequence-high").click();
  await expect(page.getByTestId("risk-tier-high")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("risk-why").fill("The model is the main evidence for the dose");
  await page.getByTestId("risk-save").click();
  await expect(page.getByTestId("risk-current")).toHaveText("Saved: high");

  await page.goto(`/projects/${id}`);
  await expect(page.getByTestId("overview-risk")).toHaveText("high");
  await page.getByTestId("overview-head").screenshot({ path: test.info().outputPath("overview-rated-risk.png") });
  await page.goto(`/projects/${id}/campaigns`);
  await expect(page.getByTestId("run-risk")).toHaveText("high");
});
