import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as optimizeApi from "../api/optimizeApi";
import { useTemplateStore } from "../store/templateStore";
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

  it("blocks submission with an accessible validation error when text and brief are both empty", async () => {
    renderPage();
    await userEvent.clear(screen.getByLabelText("Input Text"));
    await userEvent.clear(screen.getByLabelText("Brief"));
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));
    const field = screen.getByLabelText("Input Text");
    expect(await screen.findByText("Add your text, a brief, or both.")).toHaveAttribute("role", "alert");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Add your text, a brief, or both.");
    expect(optimizeApi.startTextOptimization).not.toHaveBeenCalled();
  });

  it.each(["Input Text", "Brief"])("accepts a job without %s", async (label) => {
    optimizeApi.startTextOptimization.mockResolvedValue({ job_id: "job-9" });
    renderPage();
    await userEvent.clear(screen.getByLabelText(label));
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));
    expect(await screen.findByText("progress page")).toBeInTheDocument();
  });

  it("starts from a chosen template without treating its guidance as the user's copy", () => {
    useTemplateStore.getState().setSelectedTemplate({
      name: "LinkedIn Ad",
      content_type: "ad",
      description: "Concise B2B copy.",
      prompt_pattern: "Audience + CTA",
    });
    renderPage();
    expect(screen.getByLabelText("Input Text")).toHaveValue("");
    expect(screen.getByLabelText("Brief").value).toContain("Audience + CTA");
    expect(screen.getByLabelText("Content Type")).toHaveValue("ad_copy");
    useTemplateStore.getState().clearSelectedTemplate();
  });

  it("shows a friendly alert when the backend rate-limits the request", async () => {
    optimizeApi.startTextOptimization.mockRejectedValue({ status: 429, code: "rate_limit_exceeded", message: "x" });
    renderPage();
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/rate limit/i);
    expect(screen.getByRole("button", { name: /start optimization/i })).toBeEnabled();
  });

  it("shows the backend's own reason for refusing", async () => {
    optimizeApi.startTextOptimization.mockRejectedValue({ status: 422, message: "Only English is supported offline." });
    renderPage();
    await userEvent.click(screen.getByRole("button", { name: /start optimization/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only English is supported offline.");
  });
});
