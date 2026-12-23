import type { CSSProperties } from "react";
import ReactMarkdown, { defaultUrlTransform, type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import type { MediaItemOut } from "../../../api/praxis";
import { MediaItemView } from "../../../components/MediaGallery";
import SensitiveMedia from "../../../components/SensitiveMedia";

interface MarkdownPreviewProps {
  source: string;
  className?: string;
  style?: CSSProperties;
  /** The praxis's tray, so `![](media:<id>)` draws that item inline. */
  media?: MediaItemOut[];
}

/** `media:<id>` → the id, else null. */
export function mediaRefId(src: unknown): number | null {
  const match = typeof src === "string" ? /^media:(\d+)$/.exec(src) : null;
  return match ? Number(match[1]) : null;
}

/** The markdown a tray item is written as in a body. */
export function mediaRef(id: number): string {
  return `![](media:${id})`;
}

// defaultUrlTransform blanks unknown protocols, `media:` included.
const keepMediaRefs = (url: string) =>
  mediaRefId(url) == null ? defaultUrlTransform(url) : url;

function components(media: MediaItemOut[]): Components {
  return {
    // An inline item is a block; a paragraph holding only media refs must not be a <p>.
    p: ({ node, children }) =>
      node?.children.every(
        (child) =>
          (child.type === "element" &&
            child.tagName === "img" &&
            mediaRefId(child.properties.src) != null) ||
          (child.type === "text" && !child.value.trim()),
      ) ? (
        <>{children}</>
      ) : (
        <p>{children}</p>
      ),
    img: ({ node: _node, ...props }) => {
      const id = mediaRefId(props.src);
      if (id == null) return <img {...props} />;
      const item = media.find((m) => m.id === id);
      // A ref to a removed item draws nothing.
      if (!item) return null;
      return (
        <div className="user-media mb-3">
          <SensitiveMedia item={item}>
            <MediaItemView item={item} maxHeight={384} />
          </SensitiveMedia>
        </div>
      );
    },
  };
}

/** react-markdown with archetype className/style; null for empty source. */
export default function MarkdownPreview({
  source,
  className,
  style,
  media = [],
}: MarkdownPreviewProps) {
  if (!source.trim()) return null;
  return (
    <div className={className ? `md-flow ${className}` : "md-flow"} style={style}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={keepMediaRefs}
        components={components(media)}
      >
        {source}
      </ReactMarkdown>
    </div>
  );
}
