// Mirrors backend/app/reports/models.py and backend/app/factcheck/verifier.py.

export type Verdict = "supported" | "disputed" | "unverified";

export interface Reference {
  number: number;
  source_id: string;
  title: string;
  url?: string | null;
  publisher?: string | null;
  author?: string | null;
  published_at?: string | null;
  accessed_at?: string | null;
  kind: "web" | "pdf" | "docx" | "url" | "text" | "other";
  formatted: string;
}

export interface Finding {
  claim_id: string;
  text: string;
  verdict: Verdict;
  confidence: number;
  rationale: string;
  supporting_citations: number[];
  contradicting_citations: number[];
  section?: string | null;
}

export interface ReportSection {
  heading: string;
  body: string;
}

export interface VerificationSummary {
  total: number;
  supported: number;
  disputed: number;
  unverified: number;
  method: string;
}

export interface Report {
  title: string;
  topic: string;
  generated_at: string;
  executive_summary: string;
  key_insights: string[];
  sections: ReportSection[];
  findings: Finding[];
  stats: VerificationSummary;
  methodology: string;
  references: Reference[];
  writer: string;
}

export type ExportFormat = "markdown" | "html" | "json";

export function isReport(value: unknown): value is Report {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return (
    typeof r.title === "string" &&
    typeof r.executive_summary === "string" &&
    Array.isArray(r.findings) &&
    Array.isArray(r.references) &&
    typeof r.stats === "object"
  );
}
