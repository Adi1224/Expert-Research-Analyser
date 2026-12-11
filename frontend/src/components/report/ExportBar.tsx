"use client";

import { useState } from "react";

import type { ExportFormat, Report } from "@/lib/report-types";
import { downloadBlob, exportReport, reportFileName } from "@/lib/reports-api";

const FORMATS: { format: ExportFormat; label: string }[] = [
  { format: "markdown", label: "Markdown" },
  { format: "html", label: "HTML" },
  { format: "json", label: "JSON" },
];

export function ExportBar({ report }: { report: Report }) {
  const [busy, setBusy] = useState<ExportFormat | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(format: ExportFormat) {
    setBusy(format);
    setError(null);
    try {
      downloadBlob(await exportReport(report, format), reportFileName(report, format));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    } finally {
      setBusy(null);
    }
  }

  const button =
    "rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium text-zinc-800 shadow-xs hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100 dark:hover:bg-zinc-800";

  return (
    <div className="flex shrink-0 flex-col items-start gap-2 sm:items-end print:hidden">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Export report">
        {FORMATS.map(({ format, label }) => (
          <button key={format} type="button" className={button} disabled={busy !== null} onClick={() => run(format)}>
            {busy === format ? "Exporting…" : label}
          </button>
        ))}
        <button type="button" className={button} onClick={() => window.print()}>
          Print / PDF
        </button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}
