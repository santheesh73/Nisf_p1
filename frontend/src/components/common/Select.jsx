import { labelize } from "../../utils/scoreFormatter";
import Field, { describedBy, useFieldIds } from "./Field";

export default function Select({ label, helper, options = [], error, className = "", id, ...props }) {
  const ids = useFieldIds(id);
  return (
    <Field ids={ids} label={label} helper={helper} error={error}>
      <select
        id={ids.id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, helper, error)}
        className={`w-full rounded-xl border border-slate-300/80 bg-[#fbfcf8] px-4 py-3 text-sm text-[#343449] shadow-sm outline-none transition-all hover:border-slate-400 focus:border-slate-400 focus:ring-4 focus:ring-slate-400/20 focus-visible:ring-4 focus-visible:ring-slate-400/30 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500 ${className}`}
        {...props}
      >
        {options.map((option) => {
          const value = typeof option === "string" ? option : option.value;
          const labelText = typeof option === "string" ? labelize(option) : option.label;
          return (
            <option key={value} value={value}>
              {labelText}
            </option>
          );
        })}
      </select>
    </Field>
  );
}
