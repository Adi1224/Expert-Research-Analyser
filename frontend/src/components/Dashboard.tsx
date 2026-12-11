"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ResearchJob, ResearchRequest } from "@/lib/types";
import { ReportView } from "./ReportView";
import { ResearchForm } from "./ResearchForm";

export function Dashboard() {
  const [jobs, setJobs] = useState<ResearchJob[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    api
      .listResearch()
      .then((list) => {
        if (cancelled) return;
        setJobs(list);
        setSelectedId((current) => current ?? list[0]?.id ?? null);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSubmit = useCallback(async (request: ResearchRequest) => {
    setError(null);
    try {
      const job = await api.createResearch(request);
      setJobs((prev) => [job, ...prev]);
      setSelectedId(job.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const selected = jobs.find((j) => j.id === selectedId) ?? null;

  return (
    <div className="flex flex-col gap-6">
      <section className="rounded-lg border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-950">
        <ResearchForm onSubmit={handleSubmit} />
        {error && (
          <p role="alert" className="mt-3 text-sm text-red-600">
            {error}
          </p>
        )}
      </section>

      <div className="grid gap-6 md:grid-cols-[16rem_1fr]">
        <aside aria-label="Research history" className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">History</h2>
          {loading ? (
            <p className="text-sm text-zinc-500">Loading…</p>
          ) : jobs.length === 0 ? (
            <p className="text-sm text-zinc-500">No research yet. Start with a topic above.</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {jobs.map((job) => (
                <li key={job.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(job.id)}
                    aria-current={job.id === selectedId}
                    className={`w-full truncate rounded-md px-3 py-2 text-left text-sm ${
                      job.id === selectedId
                        ? "bg-indigo-50 font-medium text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
                        : "hover:bg-zinc-100 dark:hover:bg-zinc-900"
                    }`}
                  >
                    {job.topic}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <section className="rounded-lg border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-950">
          {selected ? (
            <ReportView job={selected} />
          ) : (
            <p className="text-zinc-500">Select or start a research job to see its report.</p>
          )}
        </section>
      </div>
    </div>
  );
}
