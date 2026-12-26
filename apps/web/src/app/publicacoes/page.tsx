import Link from "@/modules/shell/link";

import { apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { PostTable } from "@/modules/posts/post-table";
import { NETWORK_LABELS, POST_STATUS, type PostListItem } from "@/modules/posts/types";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

const FILTERS = ["q", "network", "status", "deleted", "product_id", "page"];

export default async function PostsPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, FILTERS);
  const result = await apiList<Page<PostListItem>>("/post-drafts", new URLSearchParams(params));
  const key = JSON.stringify(params);

  return (
    <AppShell
      admin={admin}
      current="/publicacoes"
      title="Publicações"
      action={
        <Link className="button" href="/publicacoes/novo">
          Preparar publicação
        </Link>
      }
    >
      <form className="filters" action="/publicacoes" key={key}>
        <div className="wide">
          <label htmlFor="q">Pesquisar em título, legenda e produto</label>
          <input id="q" name="q" type="search" defaultValue={params.q} maxLength={200} />
        </div>
        <div>
          <label htmlFor="network">Rede</label>
          <select id="network" name="network" defaultValue={params.network ?? ""}>
            <option value="">Todas</option>
            {Object.entries(NETWORK_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="status">Situação</label>
          <select id="status" name="status" defaultValue={params.status ?? ""}>
            <option value="">Todas</option>
            {Object.entries(POST_STATUS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="deleted">Mostrar</label>
          <select id="deleted" name="deleted" defaultValue={params.deleted ?? ""}>
            <option value="">Ativas</option>
            <option value="true">Excluídas</option>
          </select>
        </div>
        {params.product_id && <input type="hidden" name="product_id" value={params.product_id} />}
        <div className="filter-actions">
          <button type="submit">Filtrar</button>
          <Link href="/publicacoes">Limpar</Link>
        </div>
      </form>
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : result.items.length === 0 ? (
        <p>Nenhuma publicação encontrada.</p>
      ) : (
        <PostTable key={`lista-${key}`} posts={result.items} selectable={params.deleted !== "true"} />
      )}
      {result && (
        <Pagination
          path="/publicacoes"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
