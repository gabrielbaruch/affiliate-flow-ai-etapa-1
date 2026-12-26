import Link from "@/modules/shell/link";

import { apiGet, apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { ResultFilters } from "@/modules/analytics/result-filters";
import { SummaryView } from "@/modules/analytics/summary-view";
import { FILTERS, type Options, type Summary } from "@/modules/analytics/types";
import { requireAdmin } from "@/modules/auth/session";
import { AppShell } from "@/modules/shell/app-shell";

export default async function ResultsPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, FILTERS);
  const query = new URLSearchParams(params);
  const [summary, options] = await Promise.all([
    apiList<Summary>("/analytics/summary", query),
    apiGet<Options>("/analytics/options"),
  ]);
  const records = summary?.totals.records ?? 0;
  return (
    <AppShell
      admin={admin}
      current="/resultados"
      title="Resultados"
      action={
        <>
          <Link href="/resultados/importar">Importar CSV</Link>
          <Link className="button" href="/resultados/novo">
            Registrar números
          </Link>
        </>
      }
    >
      <p className="muted">
        Só aparece aqui o que você registrou ou importou. O sistema não busca números nas redes nem
        nas lojas.
      </p>
      <ResultFilters path="/resultados" params={params} options={options} />
      {summary === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : records === 0 ? (
        <p>
          {Object.keys(params).length
            ? "Nenhum registro com estes filtros."
            : "Nenhum número registrado ainda. Registre um dia ou importe um CSV."}
        </p>
      ) : (
        <>
          <p className="rows-inline">
            <Link href={`/resultados/registros?${query}`}>
              Ver {records} {records === 1 ? "registro" : "registros"}
            </Link>
            <a href={`/api/v1/analytics/export?${query}`}>Exportar CSV</a>
          </p>
          <SummaryView summary={summary} />
        </>
      )}
    </AppShell>
  );
}
