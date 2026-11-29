import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import CriticFeedbackPanel from "../critic/CriticFeedbackPanel";
import SimulationSummary from "../simulation/SimulationSummary";
import ScoreExplanation from "./ScoreExplanation";

describe("engine transparency", () => {
  it("shows hybrid engine, judge rationale and evidence per dimension", () => {
    render(
      <ScoreExplanation
        scores={{
          engine: "hybrid",
          judge_model: "llama-3.3-70b",
          details: {
            clarity: {
              score: 82,
              heuristic_score: 70,
              judge_score: 88,
              engine: "hybrid",
              rationale: "Offer is clear.",
              evidence: "Try it free",
            },
            readability: { score: 60, heuristic_score: 60, judge_score: null, engine: "heuristic" },
          },
        }}
      />,
    );
    expect(screen.getByText(/blends an LLM judge \(llama-3.3-70b\)/)).toBeInTheDocument();
    expect(screen.getByText("Offer is clear.")).toBeInTheDocument();
    expect(screen.getByText(/Try it free/)).toBeInTheDocument();
    expect(screen.getByText(/Judge 88\.0/)).toBeInTheDocument();
    expect(document.querySelectorAll('[data-engine="hybrid"]').length).toBeGreaterThan(0);
    expect(document.querySelector('[data-engine="heuristic"]')).toBeInTheDocument();
  });

  it("says plainly when only heuristics were used", () => {
    render(<ScoreExplanation scores={{ engine: "heuristic", details: {} }} />);
    expect(screen.getByText(/heuristic baseline only/)).toBeInTheDocument();
  });

  it("labels the critic source and the simulation engines", () => {
    render(
      <>
        <CriticFeedbackPanel
          directives={[
            {
              target_dimension: "clarity",
              priority: 1,
              risk_level: "high",
              issue: "Vague.",
              rewrite_instruction: "Name it.",
              source: "llm",
            },
          ]}
        />
        <SimulationSummary
          simulation={{
            sentiment: { label: "positive", confidence: 0.9, engine: "transformer" },
            emotions: {},
            emotion_engine: "heuristic",
          }}
        />
      </>,
    );
    expect(document.querySelector('[data-engine="llm"]')).toBeInTheDocument();
    expect(document.querySelector('[data-engine="transformer"]')).toBeInTheDocument();
    expect(document.querySelector('[data-engine="heuristic"]')).toBeInTheDocument();
    expect(screen.getByText("Priority 1")).toBeInTheDocument();
  });

  it("shows the empty critic state", () => {
    render(<CriticFeedbackPanel directives={[]} />);
    expect(screen.getByText("No Critic Feedback")).toBeInTheDocument();
  });
});

describe("degraded-mode notices", () => {
  it("shows scoring warnings (e.g. non-English copy)", () => {
    render(
      <ScoreExplanation
        scores={{ engine: "heuristic", details: {}, warnings: ["Heuristic scores are calibrated for English"] }}
      />,
    );
    expect(screen.getByRole("note")).toHaveTextContent("calibrated for English");
  });

  it("renders nothing when there are no notices", async () => {
    const { default: NoticeBanner } = await import("../common/NoticeBanner");
    const { container } = render(<NoticeBanner notices={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
