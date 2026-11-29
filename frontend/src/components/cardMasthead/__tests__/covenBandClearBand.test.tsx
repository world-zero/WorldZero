/** @vitest-environment jsdom */
/** The card band's stars stay in the outer thirds so none sits on the centred wordmark (#1983, #4144). */
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { it, expect } from "vitest";
import "../../../i18n";
import { CovenBand } from "../factionBands";

it("keeps every twinkle out of the middle of the band", () => {
  const html = renderToStaticMarkup(
    <MemoryRouter>
      <CovenBand />
    </MemoryRouter>,
  );
  const lefts = [...html.matchAll(/<svg[^>]*left:([\d.]+)%/g)].map((m) => (Number(m[1]) / 100) * 340);
  expect(lefts).toHaveLength(6);
  for (const x of lefts) expect(x < 113 || x > 227, `star at ${x} of 340 is under the wordmark`).toBe(true);
});
