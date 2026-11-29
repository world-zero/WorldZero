// @vitest-environment jsdom
/** Seam: `pickFromGooglePhotos` honours "Mark new uploads as sensitive" (the import route takes no flag, so it PATCHes). */
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import "../../../i18n";
import type { MediaItemOut } from "../../../api/praxis";

vi.mock("../../../api/praxis", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../api/praxis")>()),
  setPraxisMediaSensitive: vi.fn(),
}));
vi.mock("../googlePhotosPick", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../googlePhotosPick")>()),
  runPick: vi.fn(),
}));

import { setPraxisMediaSensitive } from "../../../api/praxis";
import { runPick } from "../googlePhotosPick";
import { useComposerMedia } from "../useComposerMedia";

const patch = vi.mocked(setPraxisMediaSensitive);

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(runPick).mockResolvedValue({
    kind: "ingested",
    results: [{ filename: "a.jpg", media_item: { id: 5, sensitive: false } }],
  } as never);
  patch.mockResolvedValue({ id: 5, sensitive: true } as MediaItemOut);
});

describe("pickFromGooglePhotos", () => {
  it("marks the imported media sensitive when the poster ticked the box", async () => {
    const { result } = renderHook(() => useComposerMedia("3"));
    act(() => result.current.setUploadSensitive(true));
    await act(() => result.current.pickFromGooglePhotos(new AbortController().signal));
    expect(patch).toHaveBeenCalledWith(3, 5, true);
    expect(result.current.media).toEqual([{ id: 5, sensitive: true }]);
  });

  it("leaves it alone when the box is unticked", async () => {
    const { result } = renderHook(() => useComposerMedia("3"));
    await act(() => result.current.pickFromGooglePhotos(new AbortController().signal));
    expect(patch).not.toHaveBeenCalled();
  });
});
