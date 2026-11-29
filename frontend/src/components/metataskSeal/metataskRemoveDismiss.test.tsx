// @vitest-environment jsdom
/** Seam: MetataskRemoveConfirm's dismiss guard — no backdrop/Escape close while the remove is in flight. */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { afterEach, expect, it, vi } from "vitest";
import "../../i18n";
import MetataskRemoveConfirm from "./MetataskRemoveConfirm";

afterEach(cleanup);

function mount(applyingMetatask: number | null) {
  const cancel = vi.fn();
  render(
    <MetataskRemoveConfirm
      {...({
        metataskRemovalTarget: { id: 7, metatask_faction_slug: "coven", point_value: 60 },
        applyingMetatask,
        confirmRemoveMetatask: vi.fn(),
        cancelRemoveMetatask: cancel,
      } as unknown as ComponentProps<typeof MetataskRemoveConfirm>)}
    />,
  );
  return cancel;
}

it("ignores backdrop and Escape while applying", () => {
  const cancel = mount(7);
  fireEvent.click(screen.getByTestId("confirm-dialog").parentElement!);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(cancel).not.toHaveBeenCalled();
});

it("dismisses on Escape when idle", () => {
  const cancel = mount(null);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(cancel).toHaveBeenCalled();
});
