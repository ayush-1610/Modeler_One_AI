// Where a recorded place is in a delivered file (PD-02), how a moment is written (PD-03) and what holds a campaign's start
// (PD-01), as pure logic: no browser, no server state.
import { expect, test } from "@playwright/test";

import { lineOfPlace, partOfPlace } from "../lib/dataroom";
import { inProgress, underWayWhy } from "../lib/run-plan";
import { whenText } from "../lib/words";

const PDF = { pages: [{ page: 1 }, { page: 2 }], parts: [] };
const BOOK = { pages: [], parts: ["sheet:Data", "sheet:PK summary"] };

test("the part a place names: a page, a sheet, else the file's first", () => {
  expect(partOfPlace("p2 line 10", 1, PDF)).toBe("p2");
  expect(partOfPlace("", 2, PDF)).toBe("p2");
  expect(partOfPlace("p9", null, PDF)).toBe("p1");                  // a page the file does not have
  expect(partOfPlace("PK summary!C4", null, BOOK)).toBe("sheet:PK summary");
  expect(partOfPlace("N3", null, BOOK)).toBe("sheet:Data");
  expect(partOfPlace("body line 3", null, { pages: [], parts: ["body"] })).toBe("body");
  expect(partOfPlace("N3", null, { pages: [], parts: [] })).toBeNull();
});

test("the line and cell a place or its quote is on, and nothing guessed", () => {
  const lines = [
    { number: 1, cells: [{ text: "Medium", ref: "A1" }, { text: "pH", ref: "B1" }] },
    { number: 2, cells: [{ text: "Water", ref: "A2" }, { text: "6.5", ref: "B2" }] },
    { number: 3, cells: [{ text: "Each subject  received 100 mg", ref: "" }] },
    { number: 4, cells: [{ text: "after an overnight fast.", ref: "" }] },
  ];
  expect(lineOfPlace("B2", null, lines)).toEqual({ line: 2, cell: 2 });
  expect(lineOfPlace("Data!B2", null, lines)).toEqual({ line: 2, cell: 2 });
  expect(lineOfPlace("Data!2", null, lines)).toEqual({ line: 2, cell: null });
  expect(lineOfPlace("p1 line 3", null, lines)).toEqual({ line: 3, cell: null });
  expect(lineOfPlace("p1", "subject received 100 mg", lines)).toEqual({ line: 3, cell: null });
  expect(lineOfPlace("p1", "Each subject received 100 mg after an overnight fast.", lines)).toEqual({ line: 3, cell: null });
  expect(lineOfPlace("p1", "not in the file", lines)).toBeNull();
  expect(lineOfPlace("Z9", null, lines)).toBeNull();
});

test("a moment is written one way, in UTC and said so, whatever zone the record or the reader is in", () => {
  expect(whenText("2026-12-14T19:45:51+00:00")).toBe("14 Dec 2026, 19:45 UTC");
  expect(whenText("2026-12-15T01:15:51+05:30")).toBe("14 Dec 2026, 19:45 UTC");
  expect(whenText("2026-12-14T19:45:51Z", { seconds: true })).toBe("14 Dec 2026, 19:45:51 UTC");
  expect(whenText(null)).toBe("");
  expect(whenText("soon")).toBe("soon");
});

test("a campaign that has not ended holds the next start, with one wording", () => {
  expect(["QUEUED", "RUNNING", "ESCALATED", "AWAITING_SIGNATURE"].every(inProgress)).toBe(true);
  expect(["COMPLETED", "ABORTED", "FAILED", null].some(inProgress)).toBe(false);
  expect(underWayWhy({ id: "c1", status: "RUNNING" })).toBe("Campaign c1 is running: one campaign runs at a time.");
  expect(underWayWhy({ id: "c1", status: "AWAITING_SIGNATURE" }))
    .toBe("Campaign c1 waits on a signature: sign or abort it first; one campaign runs at a time.");
});
