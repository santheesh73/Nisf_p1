import Field, { describedBy, useFieldIds } from "./Field";

export default function Textarea({ label, helper, error, className = "", id, required, ...props }) {
  const ids = useFieldIds(id);
  return (
    <Field ids={ids} label={label} helper={helper} error={error} required={required}>
      <textarea
        id={ids.id}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, helper, error)}
        className={`min-h-40 w-full resize-y rounded-xl border border-slate-300/80 bg-[#fbfcf8] px-4 py-3 text-sm leading-6 text-[#343449] shadow-sm outline-none transition-all placeholder:text-slate-400 hover:border-slate-400 focus:border-slate-400 focus:ring-4 focus:ring-slate-400/20 focus-visible:ring-4 focus-visible:ring-slate-400/30 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500 aria-[invalid=true]:border-rose-400 ${className}`}
        {...props}
      />
    </Field>
  );
}
