import { formatDateOnly } from "@/lib/format";

import { FIELD_SOURCES, type FieldCheck, PRODUCT_FIELDS } from "./types";

/** De onde veio cada dado e quando foi verificado. */
export function FieldChecks({ checks }: { checks: Record<string, FieldCheck> }) {
  const known = Object.entries(PRODUCT_FIELDS).flatMap(([field, label]) => {
    const check = checks[field];
    return check ? [{ field, label, check }] : [];
  });
  if (known.length === 0) return null;
  return (
    <details>
      <summary>Origem de cada dado</summary>
      <dl className="facts">
        {known.map(({ field, label, check }) => (
          <div key={field}>
            <dt>{label}</dt>
            <dd>
              {FIELD_SOURCES[check.source]}, em {formatDateOnly(check.checked_at)}
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
