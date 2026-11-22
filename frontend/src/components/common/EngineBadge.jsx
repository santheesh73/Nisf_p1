import Badge from "./Badge";

const ENGINES = {
  llm: {
    label: "LLM",
    hint: "Produced by a large language model",
    className: "border-violet-300 bg-violet-100/70 text-violet-800",
  },
  hybrid: {
    label: "LLM + heuristic",
    hint: "LLM judge blended with the heuristic baseline",
    className: "border-violet-300 bg-violet-100/70 text-violet-800",
  },
  transformer: {
    label: "Transformer",
    hint: "Produced by a local transformer model",
    className: "border-cyan-300 bg-cyan-100/70 text-cyan-800",
  },
  heuristic: {
    label: "Heuristic",
    hint: "Rule-based fallback (no model involved)",
    className: "border-amber-300 bg-amber-100/70 text-amber-800",
  },
};

export default function EngineBadge({ engine, prefix }) {
  const meta = ENGINES[engine] || { label: engine || "Unknown", hint: "Engine not reported", className: "" };
  return (
    <Badge className={`px-2 py-1 text-[10px] uppercase tracking-wide ${meta.className}`}>
      <span title={meta.hint} data-engine={engine || "unknown"}>
        {prefix ? `${prefix}: ` : ""}
        {meta.label}
      </span>
    </Badge>
  );
}
