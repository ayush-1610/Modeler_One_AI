// What the Data room's Run asks before a paid run (UX-08, H1 plan Task 5, audit R07): the cost when it was estimated,
// else "The cost could not be estimated: start anyway?". A failed estimate never starts the run without asking (it once
// did: B_api_ui API-17). The pure tests run without a server.
import { expect, test } from "@playwright/test";

import { estimateGate } from "../lib/estimate";

test.describe("estimateGate (pure)", () => {
  test("a failed estimate read asks with the cost unknown", () => {
    expect(estimateGate(null, true)).toBe("ask-unknown");
    expect(estimateGate({ usd: 1.2 }, true)).toBe("ask-unknown");     // a failure wins over an earlier answer
  });

  test("an estimate in dollars is said and asked", () => {
    expect(estimateGate({ usd: 1.2 }, false)).toBe("ask-known");
    expect(estimateGate({ usd: 0 }, false)).toBe("ask-known");
  });

  test("no estimate, or one with no amount, asks with the cost unknown", () => {
    expect(estimateGate(null, false)).toBe("ask-unknown");
    expect(estimateGate({}, false)).toBe("ask-unknown");
    expect(estimateGate({ usd: Number.NaN }, false)).toBe("ask-unknown");
  });
});
