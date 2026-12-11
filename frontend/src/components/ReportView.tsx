import type { ResearchJob } from "@/lib/types";

const pct = (value: number) => `${Math.round(value * 100)}%`;

export function ReportView({ job }: { job: ResearchJob }) {
  if (job.status === "failed") {
    return (
      <div role="alert" className="rounded-md border border-red-300 bg-red-50 p-4 text-red-800">
        Research failed: {job.error ?? "unknown error"}
      </div>
    );
  }
  if (!job.report) {
    return <p className="text-zinc-500">This report is still being prepared.</p>;
  }
  const { summary, key_findings, sources } = job.report;

  return (
    <article className="flex flex-col gap-6">
      <header>
        <h2 className="text-xl font-semibold">{job.topic}</h2>
        <p className="text-sm text-zinc-500">
          {job.depth} analysis · {new Date(job.created_at).toLocaleString()}
        </p>
      </header>

      <section>
        <h3 className="mb-2 font-semibold">Summary</h3>
        <p className="leading-7">{summary}</p>
      </section>

      <section>
        <h3 className="mb-2 font-semibold">Key findings</h3>
        <ol className="flex list-decimal flex-col gap-2 pl-5">
          {key_findings.map((finding, i) => (
            <li key={i}>
              {finding.statement}{" "}
              {finding.source_indices.map((s) => (
                <sup key={s}>
                  <a href={`#source-${s + 1}`} className="text-indigo-600">
                    [{s + 1}]
                  </a>
                </sup>
              ))}
              <span className="ml-2 text-xs text-zinc-500">confidence {pct(finding.confidence)}</span>
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h3 className="mb-2 font-semibold">Sources</h3>
        <ol className="flex list-decimal flex-col gap-1 pl-5 text-sm">
          {sources.map((source, i) => (
            <li key={i} id={`source-${i + 1}`}>
              {source.url ? (
                <a href={source.url} target="_blank" rel="noreferrer" className="text-indigo-600 underline">
                  {source.title}
                </a>
              ) : (
                source.title
              )}
              <span className="ml-2 text-xs text-zinc-500">reliability {pct(source.reliability)}</span>
            </li>
          ))}
        </ol>
      </section>
    </article>
  );
}
