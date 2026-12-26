import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { formatDate, formatDateTime } from "@/lib/format";
import { EntryForm } from "@/modules/analytics/entry-form";
import { daysAgo } from "@/modules/analytics/format";
import { type Entry, SOURCE_LABELS } from "@/modules/analytics/types";
import { requireAdmin } from "@/modules/auth/session";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";

export default async function EntryPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const entry = await apiGet<Entry>(`/analytics/entries/${id}`);
  const path = `/analytics/entries/${id}`;
  return (
    <AppShell
      admin={admin}
      current="/resultados"
      title={`Registro de ${formatDate(entry.occurred_on)}, ${SOURCE_LABELS[entry.source]}`}
      action={
        entry.deleted_at ? (
          <ActionButton method="POST" path={`${path}/restore`} label="Restaurar registro" />
        ) : (
          <ActionButton
            method="DELETE"
            path={path}
            label="Excluir registro"
            confirm="Excluir este registro? Ele sai dos totais e pode ser restaurado depois."
            redirectTo="/resultados/registros"
          />
        )
      }
    >
      <p className="muted">
        {entry.import_id ? "Importado" : "Registrado"} em {formatDateTime(entry.created_at)}.{" "}
        <Link href="/resultados/registros">Ver todos os registros</Link>
      </p>
      {entry.deleted_at ? (
        <p className="notice">
          Registro excluído em {formatDateTime(entry.deleted_at)}. Restaure para editar.
        </p>
      ) : (
        <EntryForm key={entry.updated_at} entry={entry} today={daysAgo(0)} />
      )}
    </AppShell>
  );
}
