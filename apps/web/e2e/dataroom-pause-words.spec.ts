// What a Data room run paused for want of a working model waits for, said from the failure's kind the pause carries
// (the review of plan 2026-11-28-one-journey P21: the room said "its key was refused" and then pointed to Admin →
// Models, while Start pointed to Admin → Keys). A pure check of `setupWaitsFor`: no page, no API.
import { expect, test } from "@playwright/test";
import { setupWaitsFor } from "../lib/dataroom";

test("a refused key points to Keys, a spent account to its limit, and the model to Models", () => {
  expect(setupWaitsFor("key")).toMatch(/its key is fixed \(Admin → Keys\)/);
  expect(setupWaitsFor("key")).not.toMatch(/Admin → Models/);
  expect(setupWaitsFor("quota")).toMatch(/spend limit is raised or credit added/);
  for (const kind of ["model", "request", "", undefined]) {
    expect(setupWaitsFor(kind)).toMatch(/its model is set up \(Admin → Models\)/);
  }
});
