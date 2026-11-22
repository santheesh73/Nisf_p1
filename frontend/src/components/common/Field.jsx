import { useId } from "react";

// Shared accessible form-field shell: explicit <label htmlFor>, described-by helper/error text and an
// aria-live error so screen readers announce validation problems.
export function useFieldIds(providedId) {
  const generated = useId();
  const id = providedId || generated;
  return { id, helperId: `${id}-helper`, errorId: `${id}-error` };
}

export default function Field({ ids, label, helper, error, required, children }) {
  return (
    <div className="block">
      {label && (
        <label htmlFor={ids.id} className="mb-2 block text-xs font-semibold text-[#4d4f68]">
          {label}
          {required && (
            <span className="ml-0.5 text-rose-600" aria-hidden="true">
              *
            </span>
          )}
        </label>
      )}
      {children}
      {helper && !error && (
        <span id={ids.helperId} className="mt-2 block text-xs leading-5 text-[#777a91]">
          {helper}
        </span>
      )}
      {error && (
        <span id={ids.errorId} role="alert" className="mt-1.5 block text-xs font-medium text-rose-600">
          {error}
        </span>
      )}
    </div>
  );
}

export const describedBy = (ids, helper, error) => (error ? ids.errorId : helper ? ids.helperId : undefined);
