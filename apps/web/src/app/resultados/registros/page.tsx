import Link from "@/modules/shell/link";

import { apiGet, apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { EntryTable } from "@/modules/analytics/entry-table";
import { ResultFilters } from "@/modules/analytics/result-filters";
import { type Entry, FILTERS, type Options } from "@/modules/analytics/types";
import { requireAdmin } from "@/modules/auth/session";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

const PATH = "/resultados/registros";

export default async function EntriesPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, [...FILTERS, "import_id", "deleted", "page"]);
  const [result, options] = await Promise.all([
    apiList<Page<Entry>>("/analytics/entries", new URLSearchParams(params)),
    apiGet<Options>("/analytics/options"),
  ]);
  return (
    <AppShell
      admin={admin}
      current="/resultados"
      title="Registros de resultados"
      action={<Link href="/resultados">Voltar ao resumo</Link>}
    >
      <ResultFilters path={PATH} params={params} options={options} deleted />
      {params.import_id && (
        <p className="notice">
          Mostrando os registros de uma importação. <Link href={PATH}>Ver todos</Link>
        </p>
      )}
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : result.items.length === 0 ? (
        <p>Nenhum registro encontrado.</p>
      ) : (
        <EntryTable entries={result.items} />
      )}
      {result && (
        <Pagination
          path={PATH}
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
