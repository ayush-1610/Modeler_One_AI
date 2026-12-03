// The `openCard` fixture (fixtures/inputs.ts) against a page whose study row appears only after a moment, as when a
// click renames a study and the list redraws (client-confirm.spec.ts's linked study). No server is used: the page is
// set by hand. Before the fix the fixture looked for the row once, found nothing yet, and waited the whole test timeout
// for a product's card toggle that a study never has (the CI failure on PR #213).
import { expect, test } from "@playwright/test";

import { openCard } from "./fixtures/inputs";

test("a study's row drawn only after the click that renamed it is still the one opened", async ({ page }) => {
  test.setTimeout(15_000);
  await page.setContent(`<main id="list"></main>
    <script>
      setTimeout(() => {
        const row = document.createElement("button");
        row.setAttribute("aria-label", "Open the card of EXZ-101");
        row.textContent = "Open";
        row.onclick = () => {
          const panel = document.createElement("aside");
          panel.dataset.testid = "study-panel";
          panel.innerHTML = "<h2>EXZ-101</h2>";
          document.body.append(panel);
        };
        document.getElementById("list").append(row);
      }, 500);
    </script>`);
  await openCard(page, "EXZ-101");
  await expect(page.getByTestId("study-panel").getByRole("heading", { name: "EXZ-101" })).toBeVisible();
});
