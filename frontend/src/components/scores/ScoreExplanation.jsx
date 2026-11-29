import EngineBadge from "../common/EngineBadge";
import NoticeBanner from "../common/NoticeBanner";
import { formatScore, labelize } from "../../utils/scoreFormatter";

const DIMENSIONS = [
  "clarity",
  "engagement",
  "emotional_resonance",
  "readability",
  "originality",
  "brand_fit",
  "safety",
];

// Explains how each dimension was scored: engine, heuristic vs judge numbers, the judge's rationale and evidence.
export default function ScoreExplanation({ scores }) {
  const details = scores?.details || {};
  const hasDetails = DIMENSIONS.some((key) => details[key]);
  const engine = scores?.engine;

  return (
    <div className="space-y-4">
      <NoticeBanner notices={scores?.warnings} />
      <p className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
        {engine ? <EngineBadge engine={engine} prefix="Scoring" /> : null}
        {engine === "hybrid"
          ? `Each dimension blends an LLM judge (${scores?.judge_model || "model"}) with a heuristic baseline.`
          : "Scores come from the heuristic baseline only; configure an LLM provider to enable the LLM judge."}
      </p>
      {hasDetails && (
        <ul className="grid gap-3">
          {DIMENSIONS.filter((key) => details[key]).map((key) => {
            const detail = details[key];
            return (
              <li key={key} className="rounded-2xl border border-slate-300/80 bg-white/70 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-black text-slate-900">
                    {labelize(key)} <span className="ml-1 text-lg">{formatScore(detail.score)}</span>
                  </h3>
                  <EngineBadge engine={detail.engine} />
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Heuristic {formatScore(detail.heuristic_score)}
                  {detail.judge_score != null ? ` / Judge ${formatScore(detail.judge_score)}` : ""}
                </p>
                {detail.rationale && <p className="mt-2 text-sm text-slate-700">{detail.rationale}</p>}
                {detail.evidence && (
                  <blockquote className="mt-2 border-l-4 border-slate-300 pl-3 text-sm italic text-slate-600">
                    “{detail.evidence}”
                  </blockquote>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
