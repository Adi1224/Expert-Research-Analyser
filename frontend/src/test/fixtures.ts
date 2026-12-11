import type { ResearchJob } from "@/lib/types";

export function makeJob(overrides: Partial<ResearchJob> = {}): ResearchJob {
  return {
    id: "job-1",
    topic: "Solid-state batteries",
    depth: "standard",
    status: "completed",
    created_at: "2026-01-01T00:00:00Z",
    error: null,
    report: {
      summary: "Solid-state batteries promise higher energy density.",
      key_findings: [{ statement: "Energy density is higher.", confidence: 0.8, source_indices: [0] }],
      sources: [{ title: "Battery review", url: "https://example.org/review", reliability: 0.9 }],
    },
    ...overrides,
  };
}
