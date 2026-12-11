// Mirrors backend/app/schemas/research.py. Keep the two in sync.

export type ResearchDepth = "quick" | "standard" | "deep";
export type ResearchStatus = "pending" | "completed" | "failed";

export interface Source {
  title: string;
  url: string | null;
  reliability: number;
}

export interface Finding {
  statement: string;
  confidence: number;
  source_indices: number[];
}

export interface ResearchReport {
  summary: string;
  key_findings: Finding[];
  sources: Source[];
}

export interface ResearchJob {
  id: string;
  topic: string;
  depth: ResearchDepth;
  status: ResearchStatus;
  created_at: string;
  report: ResearchReport | null;
  error: string | null;
}

export interface ResearchRequest {
  topic: string;
  depth: ResearchDepth;
}
