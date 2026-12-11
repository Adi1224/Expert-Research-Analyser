import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Report } from "@/lib/report-types";

import { ReportView } from "./ReportView";

const report: Report = {
  title: "Heat pump adoption",
  topic: "Heat pumps",
  generated_at: "2026-12-11T18:00:00Z",
  executive_summary: "Sales grew 18% in 2025.[1][2]\n\nCosts are contested.[1]",
  key_insights: ["Adoption is **accelerating**.[2]"],
  sections: [{ heading: "Running costs", body: "Some sources disagree.[3]" }],
  findings: [
    {
      claim_id: "c1",
      text: "Sales grew 18% in 2025.",
      verdict: "supported",
      confidence: 0.8,
      rationale: "Corroborated by 2 independent sources.",
      supporting_citations: [1, 2],
      contradicting_citations: [],
    },
    {
      claim_id: "c2",
      text: "Running costs are lower than gas.",
      verdict: "disputed",
      confidence: 0.9,
      rationale: "1 independent source contradicts this claim.",
      supporting_citations: [1],
      contradicting_citations: [3],
    },
    {
      claim_id: "c3",
      text: "Works at minus 20 degrees.",
      verdict: "unverified",
      confidence: 0.5,
      rationale: "Only its original source backs this claim.",
      supporting_citations: [2],
      contradicting_citations: [],
    },
  ],
  stats: { total: 3, supported: 1, disputed: 1, unverified: 1, method: "heuristic" },
  methodology: "Each claim was checked against other sources.",
  references: [1, 2, 3].map((n) => ({
    number: n,
    source_id: `s${n}`,
    title: `Source ${n}`,
    url: `https://s${n}.example/page`,
    publisher: `Publisher ${n}`,
    published_at: "2026-01-01",
    kind: "web" as const,
    formatted: `Publisher ${n} (2026). Source ${n}.`,
  })),
  writer: "template",
};

afterEach(() => vi.restoreAllMocks());

describe("ReportView", () => {
  it("links numbered citations to the reference list", () => {
    render(<ReportView report={report} />);
    const [summary] = screen.getAllByText(/Sales grew 18% in 2025\./, { selector: "p" });
    const cites = within(summary).getAllByRole("link");
    expect(cites.map((a) => a.textContent)).toEqual(["[1]", "[2]"]);
    expect(cites[0]).toHaveAttribute("href", "#ref-1");
    expect(cites[0]).toHaveAttribute("title", "Source 1");
    expect(document.getElementById("ref-3")).toHaveTextContent("Source 3");
    expect(screen.getByText("accelerating").tagName).toBe("STRONG");
  });

  it("shows verdict counts and filters claims by verdict", async () => {
    const user = userEvent.setup();
    render(<ReportView report={report} />);
    const factCheck = document.getElementById("fact-check")!;
    expect(within(factCheck).getAllByRole("listitem")).toHaveLength(3);

    await user.click(within(factCheck).getByRole("radio", { name: /Disputed/ }));
    const items = within(factCheck).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    expect(items[0]).toHaveTextContent("Running costs are lower than gas.");
    expect(items[0]).toHaveTextContent("Contradicted by [3]");

    await user.click(screen.getByRole("button", { name: /Unverified/, pressed: false }));
    expect(within(factCheck).getAllByRole("listitem")[0]).toHaveTextContent("minus 20 degrees");
  });

  it("exports JSON locally without calling the API", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const createUrl = vi.fn(() => "blob:report");
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(<ReportView report={report} />);
    await user.click(screen.getByRole("button", { name: "JSON" }));

    expect(fetchSpy).not.toHaveBeenCalled();
    expect(createUrl).toHaveBeenCalledOnce();
    expect(click).toHaveBeenCalledOnce();
  });

  it("asks the backend to render Markdown and reports failures", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("nope", { status: 500 }));
    render(<ReportView report={report} />);
    await user.click(screen.getByRole("button", { name: "Markdown" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Request failed (500)");
    expect(vi.mocked(fetch).mock.calls[0][0]).toMatch(/\/reports\/export\?format=markdown$/);
  });
});
