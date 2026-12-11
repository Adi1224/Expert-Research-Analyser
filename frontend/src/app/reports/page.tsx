"use client";

import { useEffect, useRef, useState } from "react";

import { ReportView } from "@/components/report/ReportView";
import { isReport, type Report } from "@/lib/report-types";
import { fetchSampleReport } from "@/lib/reports-api";

type State = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; report: Report };

export default function ReportsPage() {
  const [state, setState] = useState<State>({ status: "loading" });
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchSampleReport(controller.signal)
      .then((report) => setState({ status: "ready", report }))
      .catch((e: unknown) => {
        if (!controller.signal.aborted) {
          setState({ status: "error", message: e instanceof Error ? e.message : "Could not load the report" });
        }
      });
    return () => controller.abort();
  }, []);

  async function openFile(file: File) {
    try {
      const data: unknown = JSON.parse(await file.text());
      if (!isReport(data)) throw new Error("That file is not an exported report.");
      setState({ status: "ready", report: data });
    } catch (e) {
      setState({ status: "error", message: e instanceof Error ? e.message : "Could not read the file" });
    }
  }

  return (
    <main className="min-h-screen bg-white dark:bg-zinc-950">
      <div className="border-b border-zinc-200 bg-zinc-50 print:hidden dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-2 text-sm sm:px-6">
          <span className="text-zinc-600 dark:text-zinc-400">
            Showing the sample report. Open a report exported as JSON to view it here.
          </span>
          <button
            type="button"
            onClick={() => fileInput.current?.click()}
            className="shrink-0 font-medium text-blue-600 hover:underline dark:text-blue-400"
          >
            Open JSON…
          </button>
          <input
            ref={fileInput}
            type="file"
            accept="application/json,.json"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void openFile(f);
              e.target.value = "";
            }}
          />
        </div>
      </div>
      {state.status === "loading" && <p className="p-10 text-center text-zinc-500">Loading report…</p>}
      {state.status === "error" && (
        <div role="alert" className="mx-auto max-w-xl p-10 text-center">
          <p className="font-medium text-zinc-900 dark:text-zinc-100">The report could not be loaded.</p>
          <p className="mt-1 text-sm text-zinc-500">{state.message}</p>
        </div>
      )}
      {state.status === "ready" && <ReportView report={state.report} />}
    </main>
  );
}
