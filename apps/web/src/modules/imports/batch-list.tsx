import { formatDateTime } from "@/lib/format";
import { ActionButton } from "@/modules/shell/action-button";
import Link from "@/modules/shell/link";

import type { Batch } from "./types";

export function BatchList({ batches }: { batches: Batch[] }) {
  if (batches.length === 0) return <p className="muted">Nenhuma importação feita.</p>;
  return (
    <ul className="rows">
      {batches.map((batch) => (
        <li key={batch.id}>
          <div>
            <strong>{batch.label}</strong>
            <p className="muted">
              {formatDateTime(batch.created_at)}. Importados: {batch.created_count}. Fora:{" "}
              {batch.skipped_count}.
              {batch.undone_at && ` Desfeita em ${formatDateTime(batch.undone_at)}.`}
            </p>
          </div>
          <div className="row-actions">
            <Link href={`/produtos/importar?batch_id=${batch.id}&status=all`}>Ver itens</Link>
            {!batch.undone_at && (
              <ActionButton
                method="POST"
                path={`/imports/${batch.id}/undo`}
                label="Desfazer"
                confirm="Descartar o que ainda está na fila desta importação? Produtos já cadastrados continuam."
              />
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
