const TITLES = {
  passed: "Claims match your text and brief",
  corrected: "Corrected before scoring",
  rejected: "Rejected: makes claims you didn't",
};
const COLORS = {
  passed: "text-emerald-800",
  corrected: "text-amber-800",
  rejected: "text-rose-700",
};

// Shows whether a variant only claims what the user said, and quotes what was wrong if not.
export default function FactCheckNote({ check }) {
  if (!check || !TITLES[check.status]) return null;
  const rulesOnly = check.engine === "rules";
  return (
    <div className={`mt-3 text-sm ${COLORS[check.status]}`}>
      <p className="font-bold">
        {rulesOnly && check.status === "passed"
          ? "Numbers match your text; other claims not checked"
          : TITLES[check.status]}
      </p>
      {check.issues?.length > 0 && (
        <ul className="mt-1 list-disc space-y-1 pl-5">
          {check.issues.map((issue) => (
            <li key={issue.quote}>
              “{issue.quote}” {issue.problem}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
