import type { Verdict } from "@/lib/report-types";

export const VERDICT_LABEL: Record<Verdict, string> = {
  supported: "Supported",
  disputed: "Disputed",
  unverified: "Unverified",
};

export const VERDICT_STYLE: Record<Verdict, { badge: string; dot: string; bar: string }> = {
  supported: {
    badge: "bg-emerald-50 text-emerald-800 ring-emerald-600/20 dark:bg-emerald-950 dark:text-emerald-300",
    dot: "bg-emerald-500",
    bar: "bg-emerald-500",
  },
  disputed: {
    badge: "bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-950 dark:text-amber-300",
    dot: "bg-amber-500",
    bar: "bg-amber-500",
  },
  unverified: {
    badge: "bg-zinc-100 text-zinc-700 ring-zinc-500/20 dark:bg-zinc-800 dark:text-zinc-300",
    dot: "bg-zinc-400",
    bar: "bg-zinc-400",
  },
};

const ICON: Record<Verdict, string> = { supported: "✓", disputed: "!", unverified: "?" };

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${VERDICT_STYLE[verdict].badge}`}
    >
      <span aria-hidden="true">{ICON[verdict]}</span>
      {VERDICT_LABEL[verdict]}
    </span>
  );
}
