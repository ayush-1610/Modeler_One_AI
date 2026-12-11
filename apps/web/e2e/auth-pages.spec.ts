// The pages before and after the app and the person's account (the owner, 2026-11-24: "we need to work in login page,
// and see what all other pages we need to have"), with the DEV sign-in this suite runs on. With Keycloak, the same pages
// are proved end to end in oidc-signing.spec.ts.
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { helpSections, roleWords, ROLES } from "../lib/help-sections";

const GUIDE = readFileSync(join(__dirname, "..", "..", "..", "docs", "USING_THE_TOOL.md"), "utf-8");
const RUNBOOK = "docs/runbooks/RUNNING_THE_SERVER.md";

test("the sign-in, signed-out and account pages say where the person stands, without the app's sidebar", async ({ page }) => {
  await page.goto("/signin?return=/projects/start");
  await expect(page.getByTestId("signin-page")).toContainText("Development sign-in");
  await expect(page.getByTestId("signin-dev")).toContainText("not a Part 11 sign-in");
  await expect(page.getByTestId("sidebar")).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("signin-dev.png"), fullPage: true });
  await page.getByTestId("signin-go").click();
  await expect(page).toHaveURL(/\/projects\/start$/);

  await page.goto("/signed-out");
  await expect(page.getByTestId("signed-out-page")).toContainText("You have signed out");
  await expect(page.getByTestId("sidebar")).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("signed-out.png"), fullPage: true });

  // the account page is inside the app, reached from the person's name in the sidebar
  await page.goto("/");
  await page.getByTestId("nav-account").click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByTestId("account-roles")).toContainText("Curator: creates projects and changes your own");
  await expect(page.getByTestId("account-dev")).toContainText("development sign-in");
  await page.screenshot({ path: test.info().outputPath("account-dev.png"), fullPage: true });

  // no-access needs Keycloak: with the DEV sign-in (every role) it is never shown
  await page.goto("/no-access");
  await expect(page).not.toHaveURL(/\/no-access$/);
});

test("an address with no page says so and keeps the way back", async ({ page }) => {
  await page.goto("/projects/no-such-project/no-such-page");
  await expect(page.getByTestId("page-not-found")).toContainText("There is no page here");
  await expect(page.getByTestId("sidebar")).toBeVisible();
});

test("Help is the user guide for the person reading it: without the administrators' sections, keys and server steps", async ({ page }) => {
  // the DEV sign-in is a viewer, curator and reviewer, not an administrator (modeler-admin)
  await page.goto("/");
  await page.getByTestId("nav-help").click();
  await expect(page).toHaveURL(/\/help$/);
  await expect(page.getByTestId("help-toc")).toContainText("The Data room");
  await expect(page.getByTestId("help-toc")).not.toContainText("AI model keys");
  await expect(page.getByTestId("help-toc")).not.toContainText("People and companies");
  await expect(page.getByTestId("help-toc")).not.toContainText("Running the server");
  await expect(page.getByTestId("help-body")).not.toContainText("ssh");
  await expect(page.getByTestId("help-body")).not.toContainText("RUNNING_THE_SERVER");
  await expect(page.getByTestId("help-body")).not.toContainText("<!-- admin -->");
  await page.getByTestId("help-toc").getByRole("link", { name: /The Data room/ }).click();
  await expect(page.locator(`[id="6a-the-data-room-drop-the-client-s-delivery-get-the-evidence-and-the-pk-sim-inputs"]`)).toBeInViewport();
  await page.screenshot({ path: test.info().outputPath("help.png") });
});

test.describe("pure: Help and the role words (R08)", () => {
  const DOC = ["Intro.", "", "## 1. Server", "<!-- admin -->", "", "ssh in", "### 1a. More", "deep", "",
               "## 2. Everyone", "```", "## not a heading", "<!-- admin -->", "```", "",
               "## 3. Keys", "", "<!-- admin -->", "keys", "#### 3a. Inner", "inner", "## 4. Last", "end"].join("\n");

  test("a non-administrator reads the guide without the marked sections and their subsections", () => {
    const text = helpSections(DOC, ["modeler-viewer", "modeler-qa"]);
    expect(text).toContain("## 2. Everyone");
    expect(text).toContain("## 4. Last");
    for (const gone of ["## 1. Server", "ssh in", "### 1a. More", "deep", "## 3. Keys", "keys", "Inner"]) {
      expect(text).not.toContain(gone);
    }
    expect(text).toContain("## not a heading\n<!-- admin -->");             // a code block is drawn as it is
  });

  test("an administrator reads every section, and never the mark", () => {
    const text = helpSections(DOC, ["modeler-admin"]);
    for (const kept of ["## 1. Server", "ssh in", "deep", "## 3. Keys", "inner", "## 4. Last"]) expect(text).toContain(kept);
    expect(text.split("\n").filter((l) => l.trim() === "<!-- admin -->")).toHaveLength(1);   // the one in the code block
  });

  test("the user guide: no ssh or server steps for a non-administrator; the runbook link for an administrator", () => {
    const user = helpSections(GUIDE, ["modeler-viewer", "modeler-curator", "modeler-reviewer", "modeler-qa"]);
    expect(user).not.toMatch(/\bssh\b/);
    expect(user).not.toContain(RUNBOOK);
    expect(user).not.toContain("## 6b.");
    expect(user).not.toContain("<!-- admin -->");
    expect(user).toContain("## 6a. The Data room");
    expect(user).toContain("## The three steps: Data room, MAP, Run");
    expect(user).toContain("## 8. The MAP");
    const admin = helpSections(GUIDE, ["modeler-admin"]);
    expect(admin).toContain(RUNBOOK);
    expect(admin).toContain("## 6b. AI model keys, end to end (the server, GroqCloud, NVIDIA, the Claude API)");  // /admin/system links it
    expect(admin).toContain("## 6c. People and companies");
    expect(admin).not.toContain("<!-- admin -->");
  });

  test("the role words say what the API lets each role do", () => {
    // QA (memberships.reads_only): every project of its company, read only; with a role that changes projects, nothing more
    expect(roleWords("modeler-qa", ["modeler-qa"])).toBe("QA: reads every project of your company, and changes or signs none");
    expect(roleWords("modeler-qa", ["modeler-qa", "modeler-curator"])).toContain("adds nothing with the curator or reviewer role");
    expect(roleWords("modeler-curator", ["modeler-curator"])).toBe("Curator: creates projects and changes your own");
    expect(roleWords("modeler-reviewer", ["modeler-reviewer"])).toContain("creates projects and changes your own, and signs");
    expect(roleWords("modeler-unknown", [])).toBe("modeler-unknown");
    expect(Object.values(ROLES).map((r) => r.can).join(" ")).not.toContain("no project access");
  });
});

test("a project's settings say who it is shared with, and no longer where its files may go", async ({ page, request }) => {
  const made = await request.post("/api/v1/projects", { headers: { Authorization: "Bearer dev" },
                                                        data: { name: "Settings Demo", compound: "Settamide" } });
  const projectId = (await made.json()).data.id as string;
  await page.goto(`/projects/${projectId}`);
  await page.getByTestId("nav-settings").click();
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/settings$`));
  await expect(page.getByTestId("settings-members")).toBeVisible();          // who it is shared with; managed on Members
  await expect(page.getByTestId("files-go")).toHaveCount(0);                 // set by an administrator for the company
  await expect(page.getByTestId("settings-members-link")).toHaveAttribute("href", `/projects/${projectId}/members`);
  await page.screenshot({ path: test.info().outputPath("settings.png"), fullPage: true });
});
