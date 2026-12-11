import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { makeJob } from "@/test/fixtures";
import { ReportView } from "./ReportView";

describe("ReportView", () => {
  it("renders summary, findings with citations, and sources", () => {
    render(<ReportView job={makeJob()} />);
    expect(screen.getByText(/higher energy density/)).toBeInTheDocument();
    expect(screen.getByText("Energy density is higher.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "[1]" })).toHaveAttribute("href", "#source-1");
    expect(screen.getByRole("link", { name: "Battery review" })).toHaveAttribute(
      "href",
      "https://example.org/review",
    );
  });

  it("shows the error for a failed job", () => {
    render(<ReportView job={makeJob({ status: "failed", report: null, error: "boom" })} />);
    expect(screen.getByRole("alert")).toHaveTextContent("boom");
  });
});
