import { describe, expect, it, vi } from "vitest";
import { API_BASE_URL, ApiError, api } from "./api";

function mockFetch(status: number, body: unknown) {
  return vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );
}

describe("api", () => {
  it("posts a research request as JSON", async () => {
    const fetchSpy = mockFetch(201, { id: "1" });
    await api.createResearch({ topic: "CRISPR", depth: "deep" });
    expect(fetchSpy).toHaveBeenCalledWith(
      `${API_BASE_URL}/research`,
      expect.objectContaining({ method: "POST", body: JSON.stringify({ topic: "CRISPR", depth: "deep" }) }),
    );
  });

  it("throws ApiError with the server's detail message", async () => {
    mockFetch(404, { detail: "Research job not found" });
    await expect(api.getResearch("missing")).rejects.toEqual(
      new ApiError("Research job not found", 404),
    );
  });
});
