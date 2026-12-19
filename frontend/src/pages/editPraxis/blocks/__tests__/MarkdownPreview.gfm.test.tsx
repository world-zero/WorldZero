/** #513 — remark-gfm renders under SSR (react-markdown is synchronous). */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, it, expect } from "vitest";
import MarkdownPreview, { mediaRef } from "../MarkdownPreview";

function html(source: string): string {
  return renderToStaticMarkup(<MarkdownPreview source={source} />);
}

describe("MarkdownPreview with remark-gfm", () => {
  it("renders a gfm table as a real <table>", () => {
    const out = html(
      "| A | B |\n| --- | --- |\n| 1 | 2 |\n",
    );
    expect(out).toContain("<table>");
    expect(out).toContain("<th>A</th>");
    expect(out).toContain("<td>1</td>");
  });

  it("renders a task list with checkbox inputs", () => {
    const out = html("- [x] done\n- [ ] todo\n");
    expect(out).toContain("<input");
    expect(out).toContain('type="checkbox"');
    expect(out).toContain("checked");
  });

  it("renders ~~strikethrough~~ as <del>", () => {
    const out = html("this is ~~gone~~ now");
    expect(out).toContain("<del>gone</del>");
  });

  it("returns nothing for an empty source", () => {
    expect(html("   ")).toBe("");
  });

  it("draws a tray photo where the body names it, outside any <p>", () => {
    const media = [
      { id: 7, praxis_id: 1, type: "image" as const, file_path: "a.png", display_path: null,
        display_order: 0, sensitive: false, created_at: "2026-01-03T00:00:00Z" },
    ];
    const out = renderToStaticMarkup(
      <MarkdownPreview source={`before\n\n${mediaRef(7)}\n\nafter ${mediaRef(99)}`} media={media} />,
    );
    expect(out).toContain('/media/a.png"');
    expect(out).toContain('<p>before</p>\n<div class="user-media');
    expect(out).toContain("<p>after </p>");
  });

  it("leaves an ordinary image alone", () => {
    expect(html("![x](https://e.org/a.png)")).toContain('<img src="https://e.org/a.png" alt="x"/>');
  });
});
