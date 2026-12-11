import { Fragment } from "react";

import type { Reference } from "@/lib/report-types";

const CITE = /\[(\d+)\]/g;

/** Renders text, turning [n] markers into links to the reference list. */
export function CitedText({ text, references }: { text: string; references: Map<number, Reference> }) {
  const parts: React.ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(CITE)) {
    const n = Number(m[1]);
    const index = m.index ?? 0;
    if (index > last) parts.push(<Fragment key={`t${last}`}>{renderBold(text.slice(last, index))}</Fragment>);
    parts.push(<Citation key={`c${index}`} n={n} reference={references.get(n)} />);
    last = index + m[0].length;
  }
  if (last < text.length) parts.push(<Fragment key={`t${last}`}>{renderBold(text.slice(last))}</Fragment>);
  return <>{parts}</>;
}

function renderBold(text: string): React.ReactNode {
  const chunks = text.split(/\*\*(.+?)\*\*/g);
  return chunks.map((c, i) => (i % 2 ? <strong key={i}>{c}</strong> : c));
}

export function Citation({ n, reference }: { n: number; reference?: Reference }) {
  if (!reference) return <sup className="text-zinc-400">[{n}]</sup>;
  return (
    <sup>
      <a
        href={`#ref-${n}`}
        title={reference.title}
        className="rounded px-0.5 font-medium text-blue-600 no-underline hover:bg-blue-50 hover:underline focus-visible:outline-2 focus-visible:outline-blue-600 dark:text-blue-400 dark:hover:bg-blue-950"
      >
        [{n}]
      </a>
    </sup>
  );
}
