// T70 (T66 R-22, 12-04 F-26): one press of "Send to the model" is one send, signed once. On the server one press, one
// step-up, made three signed publications 3 s and 7 s apart. Here the press goes through the signing step-up (the API's
// first answer is the step-up refusal; the identity window is stood in for by its message, as no Keycloak runs here),
// and the request sent after it reaches the API three times, as a browser sends a request again whose answer was lost:
// one publication, one signature. The card then says who sent it and when, and "Send again" is a new press, with its
// reason picked again. On the made-up Exampleamide's delivery (software test data, never client data), with no LLM
// provider and no engine (the DEV sign-in).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { AUTH } from "./fixtures/inputs";

const REPO = resolve(__dirname, "../../..");
const FIXTURE = join(__dirname, "fixtures", "dataroom.py");

function fixture(...args: string[]): Record<string, unknown> {
  const printed = execFileSync("uv", ["run", "python", FIXTURE, ...args], { cwd: REPO }).toString();
  return JSON.parse(printed.trim().split("\n").pop()!) as Record<string, unknown>;
}

type Sent = { publication: string; repeated: boolean; signature_id: string };

test.use({ viewport: { width: 1600, height: 1200 } });

test("one press of Send is one publication signed once, though its request reaches the API three times", async ({ page, request }) => {
  test.setTimeout(6 * 60_000);
  // --- a room ready to send, as dataroom-to-map.spec.ts brings it there
  const started = await request.post("/api/v1/projects:initiate", { headers: AUTH, multipart: {
    drug_name: "Exampleamide", extract: "false",
    files: { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from("# Proposal\nOral tablet, 100 mg.") } } });
  const projectId = (await started.json()).data.project_id as string;
  const api = `/api/v1/projects/${projectId}`;
  const room = `${api}/dataroom`;
  const zip = fixture("zip", mkdtempSync(join(tmpdir(), "dataroom-"))).zip as string;
  const up = await request.post(`${room}/uploads`, { headers: AUTH, multipart: {
    files: { name: "Exampleamide delivery.zip", mimeType: "application/zip", buffer: readFileSync(zip) } } });
  expect(up.ok(), await up.text()).toBeTruthy();
  expect((await request.post(`${room}/run`, { headers: AUTH, data: {} })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`${room}/run`, { headers: AUTH })).json()).data.state,
                    { timeout: 120_000 }).toBe("done");
  fixture("seed", join(process.env.E2E_DATA_DIR!, "read-root"), projectId);
  const card = (await (await request.get(room, { headers: AUTH })).json()).data.question;
  const confirmed = await request.put(`${room}/question`, { headers: AUTH,
    data: { card, confirmed: true, reason: "as drafted" } });
  expect(confirmed.ok(), await confirmed.text()).toBeTruthy();
  const decisions = (await (await request.get(room, { headers: AUTH })).json()).data.decisions as
    { id: string; suggested: string; on_inputs: boolean }[];
  for (const d of decisions.filter((x) => !x.on_inputs)) {
    const made = await request.post(`${room}/decisions/${encodeURIComponent(d.id)}`, { headers: AUTH,
      data: { chosen: d.suggested, reason: "as suggested" } });
    expect(made.ok(), await made.text()).toBeTruthy();
  }
  const fields = (await (await request.get(`${api}/brief`, { headers: AUTH })).json()).data.brief.fields as
    Record<string, { status: string }>;
  const drafted = Object.entries(fields).filter(([, f]) => f.status === "DRAFTED").map(([path]) => path);
  const scenarios = [0, 1].flatMap((i) => ["route", "food_state", "dose"].map((k) => `scenarios[${i}].${k}`));
  const start = await request.put(`${api}/brief`, { headers: AUTH, data: { changes: [
    ...[...drafted, ...scenarios].map((path) => ({ path, status: "CONFIRMED" })),
    ...([["m15.influence_rating", "low"], ["m15.consequence_rating", "medium"], ["acceptance.tier", "medium"],
         ["drug.modality", "small_molecule"], ["scope.pbpk_model", "full"], ["scope.site_of_action", "systemic"]] as const)
      .map(([path, value]) => ({ path, status: "EDITED", value })),
  ] } });
  expect(start.ok(), await start.text()).toBeTruthy();

  // --- the identity window, stood in for: it answers the page as Keycloak's callback does (app/auth/callback)
  await page.addInitScript(() => {
    window.open = () => {
      window.setTimeout(() => window.postMessage({ type: "modeler:stepped-up" }, window.location.origin), 200);
      return window;
    };
  });
  // the API's first answer is the step-up refusal; the request sent after the step-up reaches the API three times (its
  // answer lost twice on the way back, as a browser then sends it again: at most twice), and the page gets the last
  const reached: Sent[] = [];
  let press = 0;
  await page.route(`**${room}/publish`, async (route) => {
    press += 1;
    if (press === 1) {
      await route.fulfill({ status: 403, contentType: "application/json",
                            body: JSON.stringify({ detail: { code: "STEP_UP_REQUIRED", message: "a loa2 step-up is required to sign" } }) });
      return;
    }
    if (press > 2) {
      await route.continue();
      return;
    }
    let answer = await route.fetch();
    reached.push((await answer.json()).data as Sent);
    for (const _ of [1, 2]) {
      answer = await route.fetch();
      reached.push((await answer.json()).data as Sent);
    }
    await route.fulfill({ response: answer });
  });

  await page.goto(`/projects/${projectId}/dataroom?section=scenarios`);
  const publish = page.getByTestId("publish");
  await expect(page.getByTestId("publish-blocked")).toHaveCount(0);
  await expect(page.getByTestId("publish-sent")).toHaveCount(0);
  await page.getByTestId("publish-reason-1").click();
  await page.getByTestId("publish-send").click();
  await expect(page.getByTestId("step-up-dialog")).toBeVisible();
  await page.getByTestId("step-up-confirm").click();
  await expect(publish.getByRole("status")).toContainText("Signed");

  // one publication, signed once: every arrival of the press is answered with it
  expect(reached).toHaveLength(3);
  expect(new Set(reached.map((r) => r.publication)).size).toBe(1);
  expect(new Set(reached.map((r) => r.signature_id)).size).toBe(1);
  expect(reached.map((r) => r.repeated)).toEqual([false, true, true]);
  const events = async () => (await (await request.get(`${api}/audit?limit=2000`, { headers: AUTH })).json()).data.events as
    { action: string; resource_type: string }[];
  const sends = (all: { action: string; resource_type: string }[]) => [
    all.filter((e) => e.action === "dataroom.publish").length,
    all.filter((e) => e.action === "signature.create" && e.resource_type === "dataroom-publication").length];
  expect(sends(await events())).toEqual([1, 1]);

  // the card says it was sent, by whom and when; sending again is a new press, its reason picked again (F-26)
  await expect(page.getByTestId("publish-sent")).toContainText("Sent by Dev User at");
  const again = page.getByTestId("publish-send");
  await expect(again).toHaveText("Send again");
  await expect(again).toBeDisabled();
  await expect(again).toHaveAccessibleDescription("Pick why now first");
  await page.screenshot({ path: test.info().outputPath("dataroom-sent.png"), fullPage: true });
  await page.getByTestId("publish-reason-0").click();
  await again.click();
  await expect(publish.getByRole("status")).toContainText("Signed");
  await expect.poll(async () => sends(await events())).toEqual([2, 2]);

  // T92 (D1, D2): once sent, the record of what was sent closes the rail, and every section before the send says that a
  // change there reaches PK-Sim with the next send, with the way to it; the send's own card opens the record
  const shots = process.env.T92_SHOTS;
  await expect(page.getByTestId("rail-group-sent")).toBeVisible();
  await expect(page.getByTestId("sent-line")).toHaveCount(0);              // the send's card says it itself
  await expect(page.getByTestId("status-send")).toHaveCount(0);
  await page.getByTestId("rail-slots").click();
  await expect(page.getByTestId("sent-line")).toContainText("Sent to PK-Sim by Dev User at");
  await expect(page.getByTestId("sent-line")).toContainText("a change here reaches PK-Sim when you send again");
  // R-17: a sent value's source is its file and page, never an evidence id
  const sources = page.locator("[data-testid^='slot-source-']");
  await expect(sources.filter({ hasText: "…" })).toHaveCount(0);
  expect((await sources.allInnerTexts()).filter((t) => /\bev-[a-z]{2}-/.test(t))).toEqual([]);
  await page.screenshot({ path: shots ? join(shots, "room-sent-line.png") : test.info().outputPath("room-sent-line.png") });
  await page.getByTestId("sent-line-send").click();
  await expect(page).toHaveURL(/section=scenarios/);
  await page.getByTestId("publish-record").click();
  await expect(page).toHaveURL(/section=sent/);
  await expect(page.getByTestId("sent-record")).toBeVisible();
});
