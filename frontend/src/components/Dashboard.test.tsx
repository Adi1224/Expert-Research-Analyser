import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { makeJob } from "@/test/fixtures";
import { Dashboard } from "./Dashboard";

describe("Dashboard", () => {
  it("shows an empty state when there is no history", async () => {
    vi.spyOn(api, "listResearch").mockResolvedValue([]);
    render(<Dashboard />);
    expect(await screen.findByText(/No research yet/)).toBeInTheDocument();
  });

  it("submits a topic and shows the new report", async () => {
    vi.spyOn(api, "listResearch").mockResolvedValue([]);
    const create = vi
      .spyOn(api, "createResearch")
      .mockResolvedValue(makeJob({ id: "new", topic: "Fusion energy" }));
    const user = userEvent.setup();
    render(<Dashboard />);

    const submit = screen.getByRole("button", { name: "Analyse" });
    expect(submit).toBeDisabled();
    await user.type(screen.getByLabelText("Research topic"), "Fusion energy");
    await user.click(submit);

    expect(create).toHaveBeenCalledWith({ topic: "Fusion energy", depth: "standard" });
    expect(await screen.findByRole("heading", { name: "Fusion energy" })).toBeInTheDocument();
  });

  it("shows an error when the API is unreachable", async () => {
    vi.spyOn(api, "listResearch").mockRejectedValue(new Error("Failed to fetch"));
    render(<Dashboard />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Failed to fetch");
  });
});
