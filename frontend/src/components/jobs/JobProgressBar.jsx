import { statusLabel } from "../../utils/statusFormatter";

// Real per-iteration progress from the backend (iteration / total_iterations / percent).
// The live region announces changes politely to assistive tech.
export default function JobProgressBar({ status, progress }) {
  const percent = Math.max(0, Math.min(100, Math.round(progress?.percent ?? 0)));
  const { iteration = 0, totalIterations = 0 } = progress || {};
  const iterationText = totalIterations
    ? `Iteration ${Math.max(1, iteration)} of ${totalIterations}`
    : "Waiting to start";
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-slate-700">
        <span>{iterationText}</span>
        <span>{percent}%</span>
      </div>
      <div
        role="progressbar"
        aria-label="Optimization progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        className="h-3 overflow-hidden rounded-full bg-slate-200/80"
      >
        <div
          className="h-full rounded-full bg-slate-600 transition-all duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>
      <p aria-live="polite" className="mt-2 text-xs text-slate-500">
        {status ? `Stage: ${statusLabel(progress?.stage || status)}` : "Starting…"}
      </p>
    </div>
  );
}
