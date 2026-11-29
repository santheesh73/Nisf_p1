import { Info } from "lucide-react";

// Makes degraded modes (offline provider, English-only heuristics) visible instead of silent.
export default function NoticeBanner({ notices = [] }) {
  const items = notices.filter(Boolean);
  if (!items.length) return null;
  return (
    <div
      role="note"
      className="flex items-start gap-3 rounded-2xl border border-amber-300 bg-amber-50/90 px-4 py-3 text-sm text-amber-900 shadow-sm"
    >
      <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
      <ul className="space-y-1">
        {items.map((notice) => (
          <li key={notice}>{notice}</li>
        ))}
      </ul>
    </div>
  );
}
