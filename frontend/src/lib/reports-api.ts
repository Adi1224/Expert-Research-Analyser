import { API_BASE_URL } from "./api";
import type { ExportFormat, Report } from "./report-types";

const API_URL = API_BASE_URL.replace(/\/$/, "");

async function ensureOk(res: Response): Promise<Response> {
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`Request failed (${res.status})${detail ? `: ${detail.slice(0, 200)}` : ""}`);
  }
  return res;
}

export async function fetchSampleReport(signal?: AbortSignal): Promise<Report> {
  const res = await ensureOk(await fetch(`${API_URL}/reports/sample`, { signal }));
  return (await res.json()) as Report;
}

const EXTENSIONS: Record<ExportFormat, string> = { markdown: "md", html: "html", json: "json" };

export function reportFileName(report: Report, format: ExportFormat): string {
  const slug =
    report.title
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "")
      .slice(0, 60) || "report";
  return `${slug}.${EXTENSIONS[format]}`;
}

/** Markdown and HTML are rendered by the backend so every export matches; JSON is local. */
export async function exportReport(report: Report, format: ExportFormat): Promise<Blob> {
  if (format === "json") {
    return new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
  }
  const res = await ensureOk(
    await fetch(`${API_URL}/reports/export?format=${format}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(report),
    }),
  );
  return res.blob();
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
