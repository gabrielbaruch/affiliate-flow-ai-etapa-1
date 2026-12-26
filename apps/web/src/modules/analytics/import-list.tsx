import Link from "@/modules/shell/link";

import { formatDateTime } from "@/lib/format";
import { ActionButton } from "@/modules/shell/action-button";

import type { ImportRecord } from "./types";

export function ImportList({ imports }: { imports: ImportRecord[] }) {
  if (imports.length === 0) return <p className="muted">Nenhuma importação feita.</p>;
  return (
    <ul className="rows">
      {imports.map((item) => (
        <li key={item.id}>
          <div>
            <strong>{item.filename}</strong>
            <p className="muted">
              {formatDateTime(item.created_at)}. Gravadas: {item.created_count}. Fora:{" "}
              {item.skipped_count}.
              {item.undone_at && ` Desfeita em ${formatDateTime(item.undone_at)}.`}
            </p>
          </div>
          <div className="row-actions">
            <Link
              href={`/resultados/registros?import_id=${item.id}${item.undone_at ? "&deleted=true" : ""}`}
            >
              Ver registros
            </Link>
            {!item.undone_at && (
              <ActionButton
                method="POST"
                path={`/analytics/imports/${item.id}/undo`}
                label="Desfazer"
                confirm="Excluir todos os registros desta importação, inclusive os que você editou depois?"
              />
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
