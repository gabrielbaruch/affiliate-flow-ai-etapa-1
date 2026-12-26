import Link from "@/modules/shell/link";

import { apiList } from "@/lib/api-server";
import { formatDateTime } from "@/lib/format";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import type { ContentListItem } from "@/modules/content/types";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

export default async function ContentsPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["q", "deleted", "product_id", "page"]);
  const result = await apiList<Page<ContentListItem>>("/contents", new URLSearchParams(params));

  return (
    <AppShell
      admin={admin}
      current="/conteudos"
      title="Conteúdos"
      action={
        <Link className="button" href="/conteudos/novo">
          Criar conteúdo
        </Link>
      }
    >
      <form className="filters" action="/conteudos" key={JSON.stringify(params)}>
        <div className="wide">
          <label htmlFor="q">Pesquisar em título, gancho, legenda e hashtags</label>
          <input id="q" name="q" type="search" defaultValue={params.q} maxLength={200} />
        </div>
        <div>
          <label htmlFor="deleted">Situação</label>
          <select id="deleted" name="deleted" defaultValue={params.deleted ?? ""}>
            <option value="">Ativos</option>
            <option value="true">Excluídos</option>
          </select>
        </div>
        {params.product_id && <input type="hidden" name="product_id" value={params.product_id} />}
        <div className="filter-actions">
          <button type="submit">Filtrar</button>
          <Link href="/conteudos">Limpar</Link>
        </div>
      </form>
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : result.items.length === 0 ? (
        <p>Nenhum conteúdo encontrado.</p>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Conteúdo</th>
                <th>Produto</th>
                <th className="number">Versão</th>
                <th>Atualizado em</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((content) => (
                <tr key={content.id}>
                  <td className="break">
                    <Link href={`/conteudos/${content.id}`}>{content.title}</Link>
                  </td>
                  <td>
                    <Link href={`/produtos/${content.product.id}`}>{content.product.name}</Link>
                  </td>
                  <td className="number">{content.current_version}</td>
                  <td>{formatDateTime(content.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {result && (
        <Pagination
          path="/conteudos"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
