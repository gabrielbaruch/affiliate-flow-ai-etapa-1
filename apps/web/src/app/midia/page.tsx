import Link from "@/modules/shell/link";

import { apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { MediaGrid } from "@/modules/media/media-grid";
import {
  KIND_LABELS,
  LICENSE_LABELS,
  type MediaDetail,
  ORIGIN_LABELS,
} from "@/modules/media/types";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

const SELECTS = [
  ["kind", "Tipo", KIND_LABELS],
  ["origin", "Origem", ORIGIN_LABELS],
  ["license", "Licença", LICENSE_LABELS],
] as const;

export default async function MediaPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, [
    "q",
    "kind",
    "origin",
    "license",
    "deleted",
    "page",
  ]);
  const result = await apiList<Page<MediaDetail>>("/media", new URLSearchParams(params));

  return (
    <AppShell
      admin={admin}
      current="/midia"
      title="Biblioteca de mídia"
      action={
        <Link className="button" href="/midia/nova">
          Enviar mídia
        </Link>
      }
    >
      <form className="filters" action="/midia" key={JSON.stringify(params)}>
        <div className="wide">
          <label htmlFor="q">Pesquisar</label>
          <input id="q" name="q" type="search" defaultValue={params.q} maxLength={200} />
        </div>
        {SELECTS.map(([name, label, options]) => (
          <div key={name}>
            <label htmlFor={name}>{label}</label>
            <select id={name} name={name} defaultValue={params[name] ?? ""}>
              <option value="">Todas as opções</option>
              {Object.entries(options).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </div>
        ))}
        <div>
          <label htmlFor="deleted">Situação</label>
          <select id="deleted" name="deleted" defaultValue={params.deleted ?? ""}>
            <option value="">Ativas</option>
            <option value="true">Excluídas</option>
          </select>
        </div>
        <div className="filter-actions">
          <button type="submit">Filtrar</button>
          <Link href="/midia">Limpar</Link>
        </div>
      </form>
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : result.items.length === 0 ? (
        <p>Nenhuma mídia encontrada.</p>
      ) : (
        <MediaGrid items={result.items} />
      )}
      {result && (
        <Pagination
          path="/midia"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
