// One way in (plan 2026-11-27 step 1; the owner's D1, D2): a project starts from its proposal, read for the brief, and the
// client's file, which goes to the Data room untagged; its run starts at once and the person lands on it. Nothing is
// approved anywhere (D-27). Then Start, a value typed into its row on Inputs, and the history, opened from the Projects
// page (page review 1). Agents are off in this run (no provider key), so the brief starts from the drug name.
import { expect, test } from "@playwright/test";

import { AUTH, finishStart } from "./fixtures/inputs";

const PROPOSAL = [
  "# Technical proposal TP-E2E: PBPK model of dapagliflozin",
  "Objective: predict exposure after a single oral dose of 10 mg in healthy adults.",
  "The client will provide the dissolution profiles in three media.",
].join("\n");
const CLIENT_CSV = "study_id,time_h,conc_ng_ml\nEX-101,1,30.4\n";

test("a project starts from its proposal and the client's file; the file goes to the Data room and its run starts",
  async ({ page, request }) => {
  await page.goto("/projects/start");
  await page.getByTestId("drug-name").fill("Dapagliflozin");
  await page.getByTestId("proposal-files").setInputFiles([                            // one drop zone for everything
    { name: "proposal.md", mimeType: "text/markdown", buffer: Buffer.from(PROPOSAL) },
    { name: "client-pk.csv", mimeType: "text/csv", buffer: Buffer.from(CLIENT_CSV) },
  ]);
  await expect(page.getByTestId("mark-proposal-proposal.md")).toBeChecked();          // named like the proposal
  await expect(page.getByTestId("mark-proposal-client-pk.csv")).not.toBeChecked();
  await expect(page.getByTestId("start-files-split")).toHaveText("1 read for the brief · 1 to the Data room");
  await expect(page.locator("select")).toHaveCount(0);                                // no tag is asked (D2)
  await page.screenshot({ path: test.info().outputPath("start-from-proposal.png"), fullPage: true });
  await page.getByTestId("start-project").click();

  // the Data room, its run started by itself (D1): the person watches the files read
  await page.waitForURL(/\/projects\/[^/]+\/dataroom$/);
  await expect(page.getByTestId("run-progress")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("start-lands-on-the-data-room.png"), fullPage: true });
  // T18c: Start is the room's question section (the old /start answers 308 there)
  const projectId = /\/projects\/([^/]+)\/dataroom$/.exec(page.url())![1];
  const startUrl = `/projects/${projectId}/start`;
  await page.goto(startUrl);
  await page.waitForURL(/\/dataroom\?section=question$/);
  await expect(page.getByTestId("brief-drug-name")).toHaveText("Dapagliflozin");
  await expect(page.getByRole("button", { name: /approve/i })).toHaveCount(0);

  // Inputs opens before Start is finished (the owner's D4): a banner says what Start still needs and that nothing is
  // sent to the model until it is
  await page.goto(`/projects/${projectId}/inputs?tab=compound`);
  await expect(page.getByTestId("inputs-start-not-done")).toContainText("Nothing is sent to the model until it is");
  await finishStart(request, projectId);
  await page.reload();
  await expect(page.getByTestId("inputs-start-not-done")).toHaveCount(0);

  // a value typed into its row on Inputs, with its source: converted and graded by code, and in the model with nothing
  // to accept (D-27); the page opens on To do while something is missing, the row is on Compound
  await page.getByTestId("tab-compound").click();
  await page.getByTestId("add-open-bind.fu").click();
  const fu = page.getByTestId("add-bind.fu");
  await fu.getByLabel("value for bind.fu").fill("9");
  await fu.getByLabel("unit for bind.fu").fill("%");
  await fu.getByLabel("source type for bind.fu").selectOption("REGULATORY_REVIEW");
  await fu.getByLabel("link for bind.fu").fill("10.1000/example-review");
  await fu.getByRole("button", { name: "Add" }).click();
  await expect(page.getByTestId("record-bind.fu")).toContainText("0.09");
  await expect(page.getByRole("button", { name: /^accept/i })).toHaveCount(0);

  // the history is opened from the Projects page (page review 1), no longer from the step bar
  await page.goto("/projects");                                                       // the Projects table, the record view
  await page.getByTestId(`project-history-${projectId}`).click();
  await page.waitForURL(/\/history$/);
  await expect(page.getByText("hash chain verifies")).toBeVisible();           // in the header, on every tab
  await page.getByTestId("history-tab-versions").click();                     // the versions (slice 7)
  await expect(page.getByText("brief/main").first()).toBeVisible();
});

test("one drop zone: the proposal is marked with one click when its name does not say so, and a ZIP arrives as the client's files",
  async ({ page }) => {
    await page.goto("/projects/start");
    await page.getByTestId("drug-name").fill("Dapagliflozin");
    await page.getByTestId("proposal-files").setInputFiles([
      { name: "TP-2026-114.md", mimeType: "text/markdown", buffer: Buffer.from(PROPOSAL) },
      { name: "delivery.zip", mimeType: "application/zip", buffer: Buffer.from("PK\u0005\u0006" + "\u0000".repeat(18)) },
    ]);
    await expect(page.getByTestId("start-project")).toBeDisabled();
    await expect(page.getByTestId("start-where")).toHaveText("Mark the technical proposal, or describe the project in Context.");
    await expect(page.getByTestId("mark-proposal-delivery.zip")).not.toBeChecked();    // a ZIP is the client's files
    await page.getByTestId("mark-proposal-TP-2026-114.md").click();
    await expect(page.getByTestId("start-files-split")).toHaveText("1 read for the brief · 1 to the Data room");
    await expect(page.getByTestId("start-project")).toBeEnabled();
  });

test("a ZIP marked as the proposal reaches the brief (T18b-4, v2 S13)", async ({ page, request }) => {
  const zip = zipOf({ "TP-E2E/technical-proposal.md": PROPOSAL, "TP-E2E/annex.md": "# Annex\nDose 10 mg." });
  await page.goto("/projects/start");
  await page.getByTestId("drug-name").fill("Dapagliflozin");
  await page.getByTestId("proposal-files").setInputFiles([{ name: "delivery.zip", mimeType: "application/zip", buffer: zip }]);
  await expect(page.getByTestId("start-project")).toBeDisabled();
  await page.getByTestId("mark-proposal-delivery.zip").click();
  await expect(page.getByTestId("start-files-split")).toHaveText("1 read for the brief · 0 to the Data room");
  await expect(page.getByTestId("start-where")).toHaveText("You go to the Data room's question section, where the brief is drafted from the proposal.");
  await page.getByTestId("start-project").click();
  await page.waitForURL(/\/projects\/[^/]+\/dataroom\?section=question$/);              // the brief, not the Data room's files
  const id = /\/projects\/([^/]+)\/dataroom/.exec(page.url())![1];
  const docs = JSON.stringify((await (await request.get(`/api/v1/projects/${id}/documents`, { headers: AUTH })).json()).data);
  expect(docs).toContain("technical-proposal.md");
  expect(docs).toContain("annex.md");
});

/** A stored (uncompressed) ZIP of text files, built by hand so the spec needs no archive library. */
function zipOf(entries: Record<string, string>): Buffer {
  const crcTable = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
  const crc = (b: Buffer) => { let c = 0xffffffff; for (const x of b) c = crcTable[(c ^ x) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const parts: Buffer[] = []; const central: Buffer[] = []; let offset = 0;
  for (const [name, text] of Object.entries(entries)) {
    const n = Buffer.from(name), d = Buffer.from(text), c = crc(d);
    const local = Buffer.alloc(30); local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4); local.writeUInt32LE(c, 14);
    local.writeUInt32LE(d.length, 18); local.writeUInt32LE(d.length, 22); local.writeUInt16LE(n.length, 26);
    const cd = Buffer.alloc(46); cd.writeUInt32LE(0x02014b50, 0); cd.writeUInt16LE(20, 4); cd.writeUInt16LE(20, 6);
    cd.writeUInt32LE(c, 16); cd.writeUInt32LE(d.length, 20); cd.writeUInt32LE(d.length, 24); cd.writeUInt16LE(n.length, 28); cd.writeUInt32LE(offset, 42);
    parts.push(local, n, d); central.push(cd, n); offset += 30 + n.length + d.length;
  }
  const cdBuf = Buffer.concat(central);
  const end = Buffer.alloc(22); end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(Object.keys(entries).length, 8);
  end.writeUInt16LE(Object.keys(entries).length, 10); end.writeUInt32LE(cdBuf.length, 12); end.writeUInt32LE(offset, 16);
  return Buffer.concat([...parts, cdBuf, end]);
}
