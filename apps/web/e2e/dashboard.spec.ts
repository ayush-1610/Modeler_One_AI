// Home and Projects (the console redesign, slice 2; earlier the dashboard of plan 2026-11-06-app-design-merge §3 A):
// every number is read from the API; the projects carry their four steps from the one list read (R-N03); Projects keeps
// the cards as an option; the side navigation is fixed.
import { expect, test } from "@playwright/test";

import { AUTH } from "./fixtures/inputs";

test("Home and Projects read each project's steps from the list, and the side navigation is fixed", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Dashboardine", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nPBPK model.") } } });
  const projectId = (await started.json()).data.project_id as string;

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Home", level: 1 })).toBeVisible();
  const row = page.getByTestId("home-projects").getByTestId(`project-row-${projectId}`);
  await expect(row).toBeVisible();
  await expect(row.getByRole("img", { name: /^Data room: .*, MAP: .*, Run: [^,]*$/ })).toBeVisible();   // the three screens (T92)
  // the risk a person rated, not the record's assumed "medium" (T92, I-1): no one rated this one yet
  await expect(row).toContainText("not rated");
  await expect(row).not.toContainText("medium");
  await expect(row.getByRole("link", { name: "Confirm the brief" })).toHaveAttribute("href", `/projects/${projectId}/dataroom?section=question`);
  await expect(page.getByTestId("kpi-projects")).toContainText(/\d+/);
  await expect(page.getByTestId("dash-attention")).toBeVisible();
  await expect(page.getByTestId("dash-risk")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("home.png"), fullPage: true });

  // the side navigation is fixed and always open on a desktop (decision G1-2: no hover-open rail, no pin)
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(page.getByTestId("sidebar")).toBeVisible();
  await expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  await expect(nav.getByRole("link", { name: "Start from proposal" })).toBeVisible();
  await expect(page.getByTestId("nav-pin")).toHaveCount(0);

  // a counter opens the list it counts: Projects, the table by default, with each project's owner
  await page.getByTestId("kpi-projects").click();
  await page.waitForURL(/\/projects$/);
  await expect(nav.getByRole("link", { name: "Projects" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId(`project-row-${projectId}`)).toContainText("Dashboardine");
  await page.getByTestId("projects-filter").fill("no-such-compound-xyz");
  await expect(page.getByText("No row matches.")).toBeVisible();
  await page.getByRole("button", { name: "Clear the filter" }).click();
  await expect(page.getByTestId(`project-row-${projectId}`)).toBeVisible();

  // the cards stay as an option: each card shows its three screens and opens the one that waits
  await page.getByTestId("dash-view-cards").click();
  const card = page.getByTestId(`project-card-${projectId}`);
  await expect(card.getByRole("list", { name: "Steps" }).getByRole("listitem")).toHaveCount(3);
  await expect(card.getByRole("list", { name: "Steps" })).toContainText("Data room");
  await expect(card).toHaveAttribute("href", new RegExp(`/projects/${projectId}/`));
  await page.getByTestId("dash-search").fill("no-such-compound-xyz");
  await expect(page.getByText("No projects match.")).toBeVisible();
  await page.getByRole("button", { name: "Clear the filters" }).click();
  await expect(card).toBeVisible();
  await page.getByTestId("dash-view-list").click();                       // back to the table (remembered in this browser)

  // inside a project, the sidebar holds its own pages, History among them
  await page.goto(`/projects/${projectId}/dataroom?section=question`);
  await expect(page.getByTestId("nav-history")).toHaveAttribute("href", `/projects/${projectId}/history`);
});

// The project's Overview (UX-15, R14): one primary action, the next step's, which the steps table and "Waiting on you"
// do not repeat; the activity as five sentences, each with its raw record one link away; the question edited where it is
// set (UX-03 ST-43: the room's question section, not the retired Start address).
test("the Overview shows one primary action and five activity sentences with their raw records", async ({ page, request }) => {
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Overviewine", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nPBPK model.") } } });
  const projectId = (await started.json()).data.project_id as string;
  const audit = await request.get(`/api/v1/projects/${projectId}/audit`, { headers: AUTH });
  expect(((await audit.json()).data.events as unknown[]).length).toBeGreaterThan(5);   // more than the Overview shows

  await page.goto(`/projects/${projectId}`);
  const main = page.getByRole("main");
  // one primary action, and its words once on the page
  await expect(main.locator(".btn.primary")).toHaveCount(1);
  await expect(page.getByTestId("overview-next")).toHaveText("Confirm the brief");
  await expect(page.getByTestId("overview-next")).toHaveAttribute("href", `/projects/${projectId}/dataroom?section=question`);
  await expect(main.getByRole("link", { name: "Confirm the brief" })).toHaveCount(1);
  await expect(page.getByTestId("overview-step-start").getByRole("link", { name: "Open" }))
    .toHaveAttribute("href", `/projects/${projectId}/dataroom?section=question`);

  // the question is edited in the room's question section, not through the retired Start address
  await expect(page.getByTestId("overview-edit-question")).toHaveText("Edit the question");
  await expect(page.getByTestId("overview-edit-question")).toHaveAttribute("href", `/projects/${projectId}/dataroom?section=question`);
  await expect(page.getByTestId("overview-questions")).not.toContainText("Start");

  // five sentences, newest first, each with its raw record on History's audit trail
  const rows = page.getByTestId("overview-activity").locator("tbody tr");
  await expect(rows).toHaveCount(5);
  for (const row of await rows.all()) {
    await expect(row.locator("td").nth(1)).not.toHaveText(/^\s*$/);
    await expect(row.getByRole("link", { name: /^Raw record/ })).toHaveAttribute("href", `/projects/${projectId}/history?tab=audit`);
  }
  await page.screenshot({ path: test.info().outputPath("overview.png"), fullPage: true });
  await rows.first().getByRole("link", { name: /^Raw record/ }).click();
  await page.waitForURL(new RegExp(`/projects/${projectId}/history\\?tab=audit$`));
  await expect(page.getByTestId("audit-table")).toBeVisible();
});
