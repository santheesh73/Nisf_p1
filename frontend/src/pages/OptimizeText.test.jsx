import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as optimizeApi from "../api/optimizeApi";
import OptimizeText from "./OptimizeText";

vi.mock("../api/optimizeApi");

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={["/optimize/text"]}>
      <Routes>
        <Route path="/optimize/text" element={<OptimizeText />} />
        <Route path="/jobs/:jobId/progress" element={<div>progress page</div>} />
      </Routes>
    </MemoryRouter>,
  );

beforeEach(() => {
  vi.resetAllMocks();
  window.localStorage.clear();
});

describe("optimize form", () => {
  it("has labelled controls and submits the expected payload, then opens the progress page", async () => {
    optimizeApi.startTextOptimization.mockResolvedValue({ job_id: "job-9", status: "queued" });
    renderPage();
    await userEvent.clear(screen.getByLabelText("Input Text"));
    await userEvent.type(screen.getByLabelText("Input Text"), "Launch our analytics tool");
    await userEvent.selectOptions(screen.getByLabelText("Max Iterations"), "2");
    await userEvent.selectOptions(screen.getByLabelText("Variant Count"), "3");
    await userEvent.clear(screen.getByLabelText("Brand Terms"));
    await userEvent.type(screen.getByLabelText("Brand Terms"), "Acme,  Insight ,");
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));

    await waitFor(() => expect(screen.getByText("progress page")).toBeInTheDocument());
    expect(optimizeApi.startTextOptimization).toHaveBeenCalledWith(
      expect.objectContaining({
        text: "Launch our analytics tool",
        max_iterations: 2,
        variant_count: 3,
        brand_terms: ["Acme", "Insight"],
        content_type: "ad_copy",
        tone: "persuasive",
      }),
    );
  });

  it("blocks submission with an accessible validation error when the text is empty", async () => {
    renderPage();
    await userEvent.clear(screen.getByLabelText("Input Text"));
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));
    const field = screen.getByLabelText("Input Text");
    expect(await screen.findByText("Input text is required.")).toHaveAttribute("role", "alert");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Input text is required.");
    expect(optimizeApi.startTextOptimization).not.toHaveBeenCalled();
  });

  it("shows a friendly alert when the backend rate-limits the request", async () => {
    optimizeApi.startTextOptimization.mockRejectedValue({ status: 429, code: "rate_limit_exceeded", message: "x" });
    renderPage();
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/rate limit/i);
    expect(screen.getByRole("button", { name: /start optimization/i })).toBeEnabled();
  });

  it("surfaces backend validation errors", async () => {
    optimizeApi.startTextOptimization.mockRejectedValue({ status: 422, message: "bad" });
    renderPage();
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/rejected this optimization request/i);
  });
});
