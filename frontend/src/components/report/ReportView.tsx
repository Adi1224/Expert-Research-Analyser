"use client";

import { useMemo, useState } from "react";

import type { Finding, Reference, Report, Verdict } from "@/lib/report-types";

import { Citation, CitedText } from "./CitedText";
import { ExportBar } from "./ExportBar";
import { VERDICT_LABEL, VERDICT_STYLE, VerdictBadge } from "./VerdictBadge";

type Filter = Verdict | "all";
const VERDICTS: Verdict[] = ["supported", "disputed", "unverified"];

export function ReportView({ report }: { report: Report }) {
  const refs = useMemo(() => new Map(report.references.map((r) => [r.number, r])), [report.references]);
  const [filter, setFilter] = useState<Filter>("all");
  const findings = filter === "all" ? report.findings : report.findings.filter((f) => f.verdict === filter);
  const generated = new Date(report.generated_at);

  return (
    <article className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6 lg:py-12">
      <header className="flex flex-col gap-4 border-b border-zinc-200 pb-6 sm:flex-row sm:items-start sm:justify-between dark:border-zinc-800">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-zinc-500 dark:text-zinc-400">Research report</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-balance text-zinc-900 sm:text-3xl dark:text-zinc-50">
            {report.title}
          </h1>
          <p className="mt-2 text-sm text-zinc-500 dark:text-zinc-400">
            {report.topic} · {report.references.length} sources cited · generated{" "}
            <time dateTime={report.generated_at}>
              {Number.isNaN(generated.getTime()) ? report.generated_at : generated.toLocaleString()}
            </time>
          </p>
        </div>
        <ExportBar report={report} />
      </header>

      <section aria-label="Verification summary" className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatTile label="Claims checked" value={report.stats.total} />
        {VERDICTS.map((v) => (
          <StatTile
            key={v}
            label={VERDICT_LABEL[v]}
            value={report.stats[v]}
            dot={VERDICT_STYLE[v].dot}
            active={filter === v}
            onClick={() => setFilter(filter === v ? "all" : v)}
          />
        ))}
      </section>

      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <div className="min-w-0 space-y-10">
          <Section title="Executive summary">
            {report.executive_summary.split(/\n{2,}/).map((p, i) => (
              <p key={i}>
                <CitedText text={p} references={refs} />
              </p>
            ))}
          </Section>

          {report.key_insights.length > 0 && (
            <Section title="Key insights">
              <ul className="list-disc space-y-1.5 pl-5">
                {report.key_insights.map((k, i) => (
                  <li key={i}>
                    <CitedText text={k} references={refs} />
                  </li>
                ))}
              </ul>
            </Section>
          )}

          {report.sections.map((s, i) => (
            <Section key={i} title={s.heading}>
              {s.body.split(/\n{2,}/).map((p, j) => (
                <p key={j}>
                  <CitedText text={p} references={refs} />
                </p>
              ))}
            </Section>
          ))}

          <Section title="Fact-check" id="fact-check">
            <FilterChips filter={filter} onChange={setFilter} report={report} />
            {findings.length === 0 ? (
              <p className="text-zinc-500">No claims with this verdict.</p>
            ) : (
              <ul className="space-y-3">
                {findings.map((f) => (
                  <FindingCard key={f.claim_id} finding={f} refs={refs} />
                ))}
              </ul>
            )}
          </Section>

          <Section title="Methodology">
            <p className="text-zinc-600 dark:text-zinc-400">{report.methodology}</p>
          </Section>
        </div>

        <aside className="lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)] lg:self-start lg:overflow-y-auto">
          <References references={report.references} />
        </aside>
      </div>
    </article>
  );
}

function Section({ title, id, children }: { title: string; id?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="scroll-mt-6">
      <h2 className="mb-3 text-lg font-semibold text-zinc-900 dark:text-zinc-100">{title}</h2>
      <div className="space-y-3 leading-7 text-zinc-700 dark:text-zinc-300">{children}</div>
    </section>
  );
}

function StatTile(props: { label: string; value: number; dot?: string; active?: boolean; onClick?: () => void }) {
  const body = (
    <>
      <span className="flex items-center gap-2 text-sm text-zinc-500 dark:text-zinc-400">
        {props.dot && <span aria-hidden="true" className={`size-2 rounded-full ${props.dot}`} />}
        {props.label}
      </span>
      <span className="mt-1 block text-2xl font-semibold tabular-nums text-zinc-900 dark:text-zinc-50">
        {props.value}
      </span>
    </>
  );
  const base = "rounded-lg border p-4 text-left";
  if (!props.onClick) {
    return <div className={`${base} border-zinc-200 dark:border-zinc-800`}>{body}</div>;
  }
  return (
    <button
      type="button"
      aria-pressed={props.active}
      onClick={props.onClick}
      className={`${base} transition-colors hover:bg-zinc-50 dark:hover:bg-zinc-900 ${
        props.active
          ? "border-zinc-900 ring-1 ring-zinc-900 dark:border-zinc-100 dark:ring-zinc-100"
          : "border-zinc-200 dark:border-zinc-800"
      }`}
    >
      {body}
    </button>
  );
}

function FilterChips({ filter, onChange, report }: { filter: Filter; onChange: (f: Filter) => void; report: Report }) {
  const options: { value: Filter; label: string; count: number }[] = [
    { value: "all", label: "All", count: report.stats.total },
    ...VERDICTS.map((v) => ({ value: v, label: VERDICT_LABEL[v], count: report.stats[v] })),
  ];
  return (
    <div className="flex flex-wrap gap-2 print:hidden" role="radiogroup" aria-label="Filter claims by verdict">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={filter === o.value}
          onClick={() => onChange(o.value)}
          className={`rounded-full px-3 py-1 text-sm font-medium ${
            filter === o.value
              ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
              : "bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-700"
          }`}
        >
          {o.label} <span className="tabular-nums opacity-70">{o.count}</span>
        </button>
      ))}
    </div>
  );
}

function FindingCard({ finding: f, refs }: { finding: Finding; refs: Map<number, Reference> }) {
  const pct = Math.round(f.confidence * 100);
  return (
    <li className="rounded-lg border border-zinc-200 p-4 break-inside-avoid dark:border-zinc-800">
      <div className="flex items-start gap-3">
        <VerdictBadge verdict={f.verdict} />
        <p className="min-w-0 font-medium text-zinc-900 dark:text-zinc-100">{f.text}</p>
      </div>
      <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">{f.rationale}</p>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-zinc-600 dark:text-zinc-400">
        {f.supporting_citations.length > 0 && (
          <span>
            Supported by{" "}
            {f.supporting_citations.map((n) => (
              <Citation key={n} n={n} reference={refs.get(n)} />
            ))}
          </span>
        )}
        {f.contradicting_citations.length > 0 && (
          <span>
            Contradicted by{" "}
            {f.contradicting_citations.map((n) => (
              <Citation key={n} n={n} reference={refs.get(n)} />
            ))}
          </span>
        )}
        <span className="flex items-center gap-2" title="Confidence in this verdict">
          <span className="h-1.5 w-20 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
            <span className={`block h-full ${VERDICT_STYLE[f.verdict].bar}`} style={{ width: `${pct}%` }} />
          </span>
          <span className="tabular-nums">{pct}% confidence</span>
        </span>
        {f.section && <span className="text-zinc-400">· {f.section}</span>}
      </div>
    </li>
  );
}

function References({ references }: { references: Reference[] }) {
  return (
    <section aria-labelledby="references-heading">
      <h2 id="references-heading" className="mb-3 text-lg font-semibold text-zinc-900 dark:text-zinc-100">
        References
      </h2>
      {references.length === 0 ? (
        <p className="text-sm text-zinc-500">No sources were cited.</p>
      ) : (
        <ol className="space-y-3 text-sm">
          {references.map((r) => (
            <li
              key={r.number}
              id={`ref-${r.number}`}
              className="flex scroll-mt-6 gap-2 rounded-md p-1 target:bg-amber-50 dark:target:bg-amber-950"
            >
              <span className="w-6 shrink-0 text-right font-medium tabular-nums text-zinc-400">{r.number}.</span>
              <span className="min-w-0 break-words text-zinc-700 dark:text-zinc-300">
                <span className="font-medium text-zinc-900 dark:text-zinc-100">{r.title}</span>
                {(r.author || r.publisher) && <span> · {r.author ?? r.publisher}</span>}
                {r.published_at && <span> · {r.published_at.slice(0, 4)}</span>}
                {r.url && /^https?:\/\//.test(r.url) && (
                  <a
                    href={r.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="block truncate text-blue-600 hover:underline dark:text-blue-400"
                  >
                    {r.url.replace(/^https?:\/\/(www\.)?/, "")}
                  </a>
                )}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
