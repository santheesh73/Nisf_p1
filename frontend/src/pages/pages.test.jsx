import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as feedbackApi from "../api/feedbackApi";
import * as historyApi from "../api/historyApi";
import * as scoreApi from "../api/scoreApi";
import { addJobToHistory, getJobHistory, setHistoryOwner } from "../utils/jobHistory";
import Dashboard from "./Dashboard";
import Feedback from "./Feedback";
import History from "./History";
import ComparisonCard from "../components/variants/ComparisonCard";
import ScoreOnly from "./ScoreOnly";

vi.mock("../api/feedbackApi");
vi.mock("../api/historyApi");
vi.mock("../api/scoreApi");
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ isAuthenticated: true }) }));
vi.mock("../hooks/useBackendHealth", () => ({ useBackendHealth: () => ({ online: true, loading: false }) }));
vi.mock("../components/common/ParticleField", () => ({ default: () => null }));
vi.mock("../components/common/NeuralNetworkViz", () => ({ default: () => null }));
vi.mock("../components/charts/EmotionBarChart", () => ({
  default: ({ emotion }) => <div data-testid="emotions">{JSON.stringify(emotion)}</div>,
}));

const show = (page, entry = "/") => render(<MemoryRouter initialEntries={[entry]}>{page}</MemoryRouter>);

beforeEach(() => vi.resetAllMocks());

describe("Score page", () => {
  const response = {
    attention_coefficient: 60,
    clarity: 60,
    engine: "heuristic",
    details: {},
    warnings: ["Calibrated for English"],
    simulation: { sentiment: { label: "positive", confidence: 0.8, engine: "heuristic" }, emotions: { joy: 0.4 } },
  };

  it("reports unsafe text instead of always saying it is fine", async () => {
    scoreApi.scoreText.mockResolvedValue({ ...response, safety_check: { safe: false, flags: ["scam"] } });
    show(<ScoreOnly />);
    await userEvent.click(screen.getByRole("button", { name: /score text/i }));
    expect(await screen.findByText("Flagged: Scam")).toBeInTheDocument();
    expect(screen.queryByText("No safety issue found")).not.toBeInTheDocument();
  });

  it("shows sentiment, emotions and warnings from the response", async () => {
    scoreApi.scoreText.mockResolvedValue({ ...response, safety_check: { safe: true, flags: [] } });
    show(<ScoreOnly />);
    await userEvent.click(screen.getByRole("button", { name: /score text/i }));
    expect(await screen.findByText("80% confidence")).toBeInTheDocument();
    expect(screen.getByTestId("emotions")).toHaveTextContent("joy");
    expect(screen.getByText("Calibrated for English")).toBeInTheDocument();
    expect(screen.getByText("No safety issue found")).toBeInTheDocument();
  });
});

describe("Feedback page", () => {
  it("is prefilled from the result page and leaves the rates to the server", async () => {
    feedbackApi.submitFeedback.mockResolvedValue({});
    show(<Feedback />, "/feedback?job=j1&variant=v2");
    await userEvent.type(screen.getByLabelText("Impressions"), "200");
    await userEvent.type(screen.getByLabelText("Clicks"), "10");
    await userEvent.click(screen.getByRole("button", { name: /submit feedback/i }));
    await screen.findByText("Feedback submitted successfully.");
    const sent = feedbackApi.submitFeedback.mock.calls[0][0];
    expect(sent).toMatchObject({ job_id: "j1", variant_id: "v2", impressions: 200, clicks: 10 });
    expect(sent).not.toHaveProperty("ctr");
  });
});

describe("Dashboard", () => {
  it("shows real numbers, ignoring jobs without a score", async () => {
    const items = [{ attention_coefficient: 60 }, { attention_coefficient: 80 }, { attention_coefficient: null }];
    historyApi.getHistory.mockResolvedValue({ items });
    show(<Dashboard />);
    expect(await screen.findByText("70.0")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.queryByText("82.4")).not.toBeInTheDocument();
  });
});

describe("History", () => {
  it("does not show a failed job as scoring 0", async () => {
    historyApi.getHistory.mockResolvedValue({
      items: [{ job_id: "j1", status: "failed", attention_coefficient: null }],
    });
    show(<History />);
    await waitFor(() => expect(screen.getByText("j1")).toBeInTheDocument());
    expect(screen.queryByText(/Attention/)).not.toBeInTheDocument();
  });

  it("never shows one account's saved jobs to another on the same browser", () => {
    window.localStorage.setItem("nisf_job_history", "[]");
    setHistoryOwner("alice");
    addJobToHistory({ job_id: "secret" });
    expect(window.localStorage.getItem("nisf_job_history")).toBeNull();
    setHistoryOwner("bob");
    expect(getJobHistory()).toEqual([]);
    setHistoryOwner(null);
    expect(getJobHistory()).toEqual([]);
    setHistoryOwner("alice");
    expect(getJobHistory()).toHaveLength(1);
  });
});

describe("Comparison card", () => {
  it("explains how a higher-scoring rewrite can still lose", () => {
    const comparison = { outcome: "kept_original", engine: "llm", reason: "No rewrite won.", original_score: 67 };
    show(<ComparisonCard comparison={comparison} original={{ content: "Mine" }} />);
    expect(screen.getByText(/only replaces your text if it also wins head to head/)).toBeInTheDocument();
  });
});
