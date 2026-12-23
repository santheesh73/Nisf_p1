import Badge from "../common/Badge";
import Card from "../common/Card";
import EngineBadge from "../common/EngineBadge";

const TITLES = {
  improved: "The new copy beat your original",
  kept_original: "Your original is still the best",
};

const howItWasJudged = ({ engine, judge_independent: independent }) => {
  if (engine !== "llm") return "Compared with built-in rules, not an AI judge.";
  return independent
    ? "Judged in both orders, by a different model than the one that wrote it."
    : "Judged in both orders. The same model wrote and judged it; set a separate judge model for a fairer check.";
};

// Head-to-head result against the user's own copy, with both texts side by side.
export default function ComparisonCard({ comparison, original, best }) {
  if (!original || !TITLES[comparison?.outcome]) return null;
  const improved = comparison.outcome === "improved";
  // Rules can only say it scored higher; claiming it "beat" the original needs a real comparison.
  const title =
    improved && comparison.engine !== "llm"
      ? "The new copy scored higher than your original"
      : TITLES[comparison.outcome];
  const sides = [{ label: "Your original", text: original.content, score: comparison.original_score }];
  if (improved) sides.push({ label: "New copy", text: best?.content, score: comparison.best_score });
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-black text-slate-950">{title}</h2>
        {comparison.engine && <EngineBadge engine={comparison.engine} prefix="Compared by" />}
      </div>
      {comparison.reason && <p className="mt-2 text-sm leading-6 text-slate-700">{comparison.reason}</p>}
      <div className={`mt-4 grid gap-4 ${improved ? "md:grid-cols-2" : ""}`}>
        {sides.map((side) => (
          <section key={side.label} className="rounded-2xl border border-slate-300/80 bg-white/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-black text-slate-900">{side.label}</h3>
              <Badge className="border-slate-300 bg-slate-100/70 text-slate-700">
                Score {Number(side.score ?? 0).toFixed(1)}
              </Badge>
            </div>
            <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-slate-700">{side.text}</p>
          </section>
        ))}
      </div>
      {!improved && comparison.engine === "llm" && (
        <p className="mt-3 text-sm leading-6 text-slate-700">
          A rewrite below may show a higher score. It only replaces your text if it also wins head to head.
        </p>
      )}
      <p className="mt-3 text-xs leading-5 text-slate-500">
        {howItWasJudged(comparison)} This is a prediction, not measured campaign results.
      </p>
    </Card>
  );
}
