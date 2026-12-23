import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as jobsApi from "../api/jobsApi";
import JobResult from "./JobResult";

vi.mock("../api/jobsApi");
vi.mock("../components/simulation/SimulationSummary", () => ({ default: () => null }));

const score = (value) => ({ attention_coefficient: value, engine: "hybrid", details: {} });
const original = { id: "original", content: "My old copy", iteration: 0, score: score(50) };
const winner = { id: "v1", content: "My new copy", iteration: 0, angle: "pain_point", score: score(80) };
const usage = { calls: 12, failed_calls: 0, prompt_tokens: 1200, completion_tokens: 240, models: ["groq/m"] };
const comparison = {
  outcome: "improved",
  engine: "llm",
  reason: "Clearer offer.",
  original_score: 50,
  best_score: 80,
  judge_independent: true,
};

const show = async (overrides) => {
  jobsApi.getJobResult.mockResolvedValue({
    job_id: "j",
    status: "completed",
    best_variant: winner,
    variants: [winner],
    original,
    comparison,
    llm_usage: { ...usage, cost_usd: 0.0012 },
    ...overrides,
  });
  render(
    <MemoryRouter initialEntries={["/jobs/j/result"]}>
      <Routes>
        <Route path="/jobs/:jobId/result" element={<JobResult />} />
      </Routes>
    </MemoryRouter>,
  );
  await screen.findByText("Best Variant");
};

beforeEach(() => vi.resetAllMocks());

describe("JobResult evidence", () => {
  it("shows both texts, the reason, the angle and the cost when the rewrite won", async () => {
    await show();
    expect(screen.getByText("The new copy beat your original")).toBeInTheDocument();
    expect(screen.getByText("My old copy")).toBeInTheDocument();
    expect(screen.getByText("Clearer offer.")).toBeInTheDocument();
    expect(screen.getByText(/different model than the one that wrote it/)).toBeInTheDocument();
    expect(screen.getByText("Pain Point")).toBeInTheDocument();
    expect(screen.getByText("$0.00120")).toBeInTheDocument();
  });

  it("says so plainly when the original was kept", async () => {
    await show({
      best_variant: original,
      comparison: { outcome: "kept_original", engine: "heuristic", reason: "No rewrite clearly beat your original." },
    });
    expect(screen.getByText("Your original is still the best")).toBeInTheDocument();
    expect(screen.getByText(/built-in rules, not an AI judge/)).toBeInTheDocument();
    expect(screen.queryByText("New copy")).not.toBeInTheDocument();
  });

  it("does not claim a win when only built-in rules compared the texts", async () => {
    await show({ comparison: { ...comparison, engine: "heuristic" } });
    expect(screen.getByText("The new copy scored higher than your original")).toBeInTheDocument();
    expect(screen.queryByText("The new copy beat your original")).not.toBeInTheDocument();
  });

  it("quotes the claim that got a variant rejected", async () => {
    const issues = [{ quote: "for just $49", problem: "Your text says from $49." }];
    const bad = { ...winner, id: "v2", content: "Bad", fact_check: { status: "rejected", engine: "llm", issues } };
    const good = { ...winner, fact_check: { status: "passed", engine: "rules", issues: [] } };
    await show({ best_variant: good, variants: [good, bad] });
    expect(screen.getByText("Rejected: makes claims you didn't")).toBeInTheDocument();
    expect(screen.getByText(/for just \$49/)).toBeInTheDocument();
    expect(screen.getAllByText("Numbers match your text; other claims not checked")).toHaveLength(2);
  });

  it("never shows an unknown cost as zero", async () => {
    await show({ llm_usage: { ...usage, cost_usd: null } });
    expect(screen.getByText("Unknown (set LLM_PRICES)")).toBeInTheDocument();
  });

  it("still renders jobs saved before comparisons existed", async () => {
    await show({ original: null, comparison: null, llm_usage: null });
    expect(screen.queryByText("AI Usage")).not.toBeInTheDocument();
    expect(screen.queryByText(/your original/i)).not.toBeInTheDocument();
  });
});
