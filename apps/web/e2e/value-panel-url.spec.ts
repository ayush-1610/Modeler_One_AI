// The value panel (UX-22) shows a source's address as a link only when it is http(s): a url is data read from a document
// or an agent, so `javascript:` and other schemes are shown as text, never as a link that runs on a click.
import { expect, test } from "@playwright/test";

import { httpUrl } from "../components/kit/ValuePanel";

test("a source's address is a link only when it is http or https", () => {
  expect(httpUrl("https://doi.org/10.1000/x")).toBe("https://doi.org/10.1000/x");
  expect(httpUrl("http://example.org/a b")).toBe("http://example.org/a%20b");
  expect(httpUrl("javascript:alert(1)")).toBeNull();
  expect(httpUrl(" JavaScript:alert(1)")).toBeNull();
  expect(httpUrl("data:text/html,<b>x</b>")).toBeNull();
  expect(httpUrl("not a url")).toBeNull();
  expect(httpUrl("")).toBeNull();
  expect(httpUrl(null)).toBeNull();
  expect(httpUrl(undefined)).toBeNull();
});
