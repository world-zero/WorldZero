/**
 * #3077 — `proofDropHandlers` (spread by `FilePicker` in every composer) driven
 * into the real `handleFileChange`, the same path a browsed pick takes. Events
 * are plain objects (node env); real firing and window listeners are live QA.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import type { DragEvent as ReactDragEvent } from "react";
import i18n from "../../../i18n";
import {
  useComposerMedia,
  MAX_FILE_SIZE,
  MEDIA_EXTENSIONS,
  asMedia,
  joinErrors,
} from "../useComposerMedia";
import {
  refuseStrayFileDrop,
  noteDragStart,
  noteDragEnd,
} from "../strayFileDrop";
import { proofDropHandlers } from "../archetypes/controls";

vi.mock("../mediaBatchUpload", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../mediaBatchUpload")>()),
  uploadMediaInChunks: vi.fn(),
}));
import { uploadMediaInChunks } from "../mediaBatchUpload";
const uploadMock = vi.mocked(uploadMediaInChunks);

function tray(idParam: string) {
  let captured: ReturnType<typeof useComposerMedia> | undefined;
  function Probe() {
    captured = useComposerMedia(idParam);
    return null;
  }
  renderToStaticMarkup(<Probe />);
  if (!captured) throw new Error("the probe never rendered");
  return captured;
}

const aFile = (over: Partial<File> = {}) =>
  ({ name: "clip.mp4", size: 1_000, type: "video/mp4", ...over }) as File;

/** `folders`: files that are really directories; only `items` says so (#3135). */
function aDrag(
  types: string[],
  files: File[] = [],
  {
    folders = [] as string[],
    target = null as unknown,
    // During a drag `files` is empty but `items` still names each type.
    itemTypes = [] as string[],
  } = {},
) {
  return {
    defaultPrevented: false,
    preventDefault() {
      this.defaultPrevented = true;
    },
    target,
    dataTransfer: {
      types,
      files,
      items: [
        ...files.map((file) => ({
          kind: "file",
          type: file.type,
          webkitGetAsEntry: () => ({
            name: file.name,
            isDirectory: folders.includes(file.name),
          }),
        })),
        ...itemTypes.map((type) => ({ kind: "file", type })),
      ],
      dropEffect: "move",
    },
  };
}
const anElement = (insideEditor: boolean) => ({
  closest: (selector: string) =>
    insideEditor && selector === ".cm-editor" ? {} : null,
});
const asReact = (drag: ReturnType<typeof aDrag>) =>
  drag as unknown as ReactDragEvent;
const asNative = (drag: ReturnType<typeof aDrag>) =>
  drag as unknown as DragEvent;

beforeEach(() => {
  vi.restoreAllMocks();
  uploadMock.mockReset();
  uploadMock.mockResolvedValue({ uploaded: [], errors: [] });
});

describe("a file dropped on the Proof control", () => {
  it("is offered as a drop target, or the browser never fires the drop", () => {
    const drag = aDrag(["Files"]);
    proofDropHandlers(() => {}).onDragOver(asReact(drag));
    expect(drag.defaultPrevented).toBe(true);
    expect(drag.dataTransfer.dropEffect).toBe("copy");
  });

  it("takes the path a browsed file takes, all of them at once", async () => {
    const files = [aFile(), aFile({ name: "song.mp3", type: "audio/mpeg" })];
    const drop = aDrag(["Files"], files);

    proofDropHandlers(tray("3").handleFileChange).onDrop(asReact(drop));
    await Promise.resolve();

    expect(drop.defaultPrevented).toBe(true);
    expect(uploadMock).toHaveBeenCalledWith(3, files, false);
  });

  it("is refused with the line a browsed oversized file gets", () => {
    const translate = vi.spyOn(i18n, "t");
    const drop = aDrag(["Files"], [aFile({ size: MAX_FILE_SIZE + 1 })]);

    proofDropHandlers(tray("3").handleFileChange).onDrop(asReact(drop));

    expect(translate).toHaveBeenCalledWith(
      "forms:editPraxis.errors.fileTooLarge",
      { count: 1, names: "clip.mp4" },
    );
    expect(uploadMock).not.toHaveBeenCalled();
  });

  it("does nothing at all when the drag says Files and carries none (#3135)", () => {
    // E.g. an image from another tab; `handleFileChange([])` would clear the error.
    const onFiles = vi.fn();
    const drop = aDrag(["Files"], []);

    proofDropHandlers(onFiles).onDrop(asReact(drop));

    expect(onFiles).not.toHaveBeenCalled();
    expect(drop.defaultPrevented).toBe(true);
  });

  it("refuses a folder by name and still takes the clip beside it (#3135)", async () => {
    const translate = vi.spyOn(i18n, "t");
    const clip = aFile();
    // A directory's `type` is guessed from its name; only `items` is trusted.
    const folder = aFile({ name: "holiday.png", type: "image/png" });
    const drop = aDrag(["Files"], [folder, clip], { folders: ["holiday.png"] });

    proofDropHandlers(tray("3").handleFileChange).onDrop(asReact(drop));
    await Promise.resolve();

    expect(translate).toHaveBeenCalledWith("forms:editPraxis.errors.notMedia", {
      count: 1,
      names: "holiday.png",
    });
    expect(uploadMock).toHaveBeenCalledWith(3, [clip], false);
  });

  it("refuses a folder dropped alone, and asks the server nothing (#3135)", () => {
    const translate = vi.spyOn(i18n, "t");
    const drop = aDrag(["Files"], [aFile({ name: "trip", type: "" })], {
      folders: ["trip"],
    });

    proofDropHandlers(tray("3").handleFileChange).onDrop(asReact(drop));

    expect(translate).toHaveBeenCalledWith("forms:editPraxis.errors.notMedia", {
      count: 1,
      names: "trip",
    });
    expect(uploadMock).not.toHaveBeenCalled();
  });

  it("refuses a PDF by name before any request is made (#3135)", () => {
    const translate = vi.spyOn(i18n, "t");
    const drop = aDrag(
      ["Files"],
      [aFile({ name: "notes.pdf", type: "application/pdf" })],
    );

    proofDropHandlers(tray("3").handleFileChange).onDrop(asReact(drop));

    expect(translate).toHaveBeenCalledWith("forms:editPraxis.errors.notMedia", {
      count: 1,
      names: "notes.pdf",
    });
    expect(uploadMock).not.toHaveBeenCalled();
  });

  it("leaves a dragged text selection alone", () => {
    const onFiles = vi.fn();
    const drag = aDrag(["text/plain"]);
    const handlers = proofDropHandlers(onFiles);

    handlers.onDragOver(asReact(drag));
    handlers.onDrop(asReact(drag));

    expect(drag.defaultPrevented).toBe(false);
    expect(onFiles).not.toHaveBeenCalled();
  });
});

describe("a file dropped anywhere else on the composer", () => {
  it("does not navigate the browser away from the draft", () => {
    const drop = aDrag(["Files"]);
    refuseStrayFileDrop(asNative(drop));
    expect(drop.defaultPrevented).toBe(true);
  });

  it("leaves text dragged inside the body editor to the browser", () => {
    const drag = aDrag(["text/plain", "text/html"]);
    refuseStrayFileDrop(asNative(drag));
    expect(drag.defaultPrevented).toBe(false);
    expect(drag.dataTransfer.dropEffect).toBe("move");
  });

  it("reads as not droppable off the Proof control (#3135)", () => {
    const drag = aDrag(["Files"], [], { target: anElement(false) });
    refuseStrayFileDrop(asNative(drag));
    expect(drag.defaultPrevented).toBe(true);
    expect(drag.dataTransfer.dropEffect).toBe("none");
  });

  it("keeps the cursor the Proof control already set", () => {
    const drag = aDrag(["Files"], [], { target: anElement(false) });
    proofDropHandlers(() => {}).onDragOver(asReact(drag));
    refuseStrayFileDrop(asNative(drag));
    expect(drag.dataTransfer.dropEffect).toBe("copy");
  });

  it("does not switch off the body editor's own dropped-file handling", () => {
    // "none" here would block CodeMirror's text-file drop.
    const drag = aDrag(["Files"], [], { target: anElement(true) });
    refuseStrayFileDrop(asNative(drag));
    expect(drag.defaultPrevented).toBe(true);
    expect(drag.dataTransfer.dropEffect).toBe("move");
  });

  it("finds the editor from a text node inside it, which Firefox can target", () => {
    const drag = aDrag(["Files"], [], {
      target: { parentElement: anElement(true) },
    });
    refuseStrayFileDrop(asNative(drag));
    expect(drag.dataTransfer.dropEffect).toBe("move");
  });
});

describe("a drag that began on this page (#3172)", () => {
  afterEach(() => noteDragEnd());

  it("is not a pick, whatever Chrome lists under Files", () => {
    const onFiles = vi.fn();
    noteDragStart();
    const drop = aDrag(["Files"], [aFile({ name: "a.png", type: "image/png" })]);
    const handlers = proofDropHandlers(onFiles);

    handlers.onDragOver(asReact(drop));
    handlers.onDrop(asReact(drop));

    expect(onFiles).not.toHaveBeenCalled();
    expect(drop.defaultPrevented).toBe(false);
    // ...and the window guard then reads it as a miss.
    refuseStrayFileDrop(asNative(drop));
    expect(drop.dataTransfer.dropEffect).toBe("none");
  });

  it("is over once it ends, so the next file from the desktop is a pick", () => {
    const onFiles = vi.fn();
    noteDragStart();
    noteDragEnd();
    proofDropHandlers(onFiles).onDrop(asReact(aDrag(["Files"], [aFile()])));
    expect(onFiles).toHaveBeenCalledTimes(1);
  });
});

describe("a photo, clip or sound dragged over the write-up (#3172)", () => {
  const overEditor = (itemTypes: string[]) =>
    aDrag(["Files"], [], { target: anElement(true), itemTypes });

  it("reads as not droppable, like the rest of the page", () => {
    const drag = overEditor(["image/png"]);
    refuseStrayFileDrop(asNative(drag));
    expect(drag.defaultPrevented).toBe(true);
    expect(drag.dataTransfer.dropEffect).toBe("none");
  });

  it("leaves a text file to the editor", () => {
    const drag = overEditor(["text/plain"]);
    refuseStrayFileDrop(asNative(drag));
    expect(drag.dataTransfer.dropEffect).toBe("move");
  });

  it("keeps today's behaviour when the types cannot be read", () => {
    const drag = overEditor([""]);
    refuseStrayFileDrop(asNative(drag));
    expect(drag.dataTransfer.dropEffect).toBe("move");
  });
});

describe("media the browser gave no type (#3172)", () => {
  it("is taken by its extension and uploaded carrying a type", async () => {
    const mov = aFile({ name: "clip.MOV", type: "" });
    proofDropHandlers(tray("3").handleFileChange).onDrop(
      asReact(aDrag(["Files"], [mov])),
    );
    await Promise.resolve();
    const sent = uploadMock.mock.calls[0][1];
    expect(sent.map((f) => [f.name, f.type])).toEqual([["clip.MOV", "video/mov"]]);
  });

  it("is an image when it is a HEIC, whatever the case", () => {
    expect(asMedia(aFile({ name: "photo.HEIC", type: "" }))?.type).toBe(
      "image/heic",
    );
  });

  it("is refused by name when the extension is not one the server stores", () => {
    const translate = vi.spyOn(i18n, "t");
    const drop = aDrag(
      ["Files"],
      [
        aFile({ name: "notes.xyz", type: "" }),
        aFile({ name: "clip.mkv", type: "" }),
      ],
    );

    proofDropHandlers(tray("3").handleFileChange).onDrop(asReact(drop));

    expect(translate).toHaveBeenCalledWith("forms:editPraxis.errors.notMedia", {
      count: 2,
      names: "notes.xyz, clip.mkv",
    });
    expect(uploadMock).not.toHaveBeenCalled();
  });

  it("is judged by its type when it has one, so a folder named like a picture is out", () => {
    expect(asMedia(aFile({ name: "song.mp3", type: "application/pdf" }))).toBeNull();
    expect(asMedia(aFile({ name: "holiday.png", type: "inode/directory" }))).toBeNull();
  });

  it("uses the extensions the server stores, no more and no fewer", () => {
    const python = readFileSync(
      new URL("../../../../../backend/services/media.py", import.meta.url),
      "utf8",
    );
    const table = python.slice(
      python.indexOf("_SAFE_EXTENSIONS:"),
      python.indexOf("_CANONICAL_EXTENSION:"),
    );
    // ["image", "{...}", "video", ...]: a kind, then the extensions it owns.
    const parts = table.split(/MediaType\.(image|video|audio):/).slice(1);
    const fromServer: Record<string, string[]> = {};
    for (let i = 0; i < parts.length; i += 2) {
      fromServer[parts[i]] = [...parts[i + 1].matchAll(/"(\.\w+)"/g)].map(
        (m) => m[1],
      );
    }
    expect(Object.keys(fromServer).sort()).toEqual(
      Object.keys(MEDIA_EXTENSIONS).sort(),
    );
    for (const [kind, extensions] of Object.entries(MEDIA_EXTENSIONS)) {
      expect([...extensions].sort(), kind).toEqual(fromServer[kind].sort());
    }
  });
});

describe("a refusal and a later image error (#3172)", () => {
  it("share the line, both sentences readable", () => {
    expect(joinErrors("Not media: a.pdf.", "Could not process b.png.")).toBe(
      "Not media: a.pdf. Could not process b.png.",
    );
    expect(joinErrors("", "Could not process b.png.")).toBe("Could not process b.png.");
  });
});
