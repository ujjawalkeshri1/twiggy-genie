import { Fragment, type ReactNode } from "react";

/** Minimal, safe formatter for Genie's replies: **bold**, *italic*, `code` and "- " lists. No HTML is injected. */
function inline(text: string, keyPrefix: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g);
  return parts.map((part, index) => {
    const key = `${keyPrefix}-${index}`;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4)
      return (
        <strong key={key} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      );
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2)
      return (
        <code key={key} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.8em]">
          {part.slice(1, -1)}
        </code>
      );
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2)
      return <em key={key}>{part.slice(1, -1)}</em>;
    return <Fragment key={key}>{part}</Fragment>;
  });
}

export function RichText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  const flush = (key: string) => {
    if (list.length) {
      const items = list;
      blocks.push(
        <ul key={`ul-${key}`} className="my-2 space-y-1.5 pl-1">
          {items.map((item, i) => (
            <li key={i} className="flex gap-2">
              <span className="mt-2 size-1 shrink-0 rounded-full bg-terracotta" />
              <span>{inline(item, `li-${key}-${i}`)}</span>
            </li>
          ))}
        </ul>,
      );
      list = [];
    }
  };
  text.split("\n").forEach((line, index) => {
    const bullet = /^\s*[-•]\s+(.*)$/.exec(line);
    if (bullet?.[1] !== undefined) {
      list.push(bullet[1]);
      return;
    }
    flush(String(index));
    if (line.trim())
      blocks.push(
        <p key={`p-${index}`} className="my-1.5 first:mt-0 last:mb-0">
          {inline(line, `p-${index}`)}
        </p>,
      );
  });
  flush("end");
  return <div className="text-[0.95rem] leading-relaxed">{blocks}</div>;
}
