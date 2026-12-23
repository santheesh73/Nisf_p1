import Card from "../common/Card";

const formatCost = (cost) => {
  if (cost == null) return "Unknown (set LLM_PRICES)";
  return `$${cost.toFixed(cost < 0.01 ? 5 : 3)}`;
};

export default function LlmUsageCard({ usage }) {
  if (!usage?.calls) return null;
  const items = [
    ["Calls", usage.failed_calls ? `${usage.calls} (${usage.failed_calls} failed)` : usage.calls],
    ["Tokens in / out", `${usage.prompt_tokens.toLocaleString()} / ${usage.completion_tokens.toLocaleString()}`],
    ["Cost", formatCost(usage.cost_usd)],
    ["Models", (usage.models || []).join(", ")],
  ];
  return (
    <Card>
      <h2 className="text-lg font-black text-slate-950">AI Usage</h2>
      <dl className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {items.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs font-bold uppercase tracking-wide text-slate-500">{label}</dt>
            <dd className="mt-1 break-words text-sm font-semibold text-slate-900">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
