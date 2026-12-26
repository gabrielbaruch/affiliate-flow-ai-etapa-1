import Link from "@/modules/shell/link";

import { apiList } from "@/lib/api-server";
import { formatDateTime } from "@/lib/format";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import {
  type AffiliateLink,
  type Page,
  type Platform,
  PLATFORM_LABELS,
} from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

type LinkItem = AffiliateLink & { product: { id: string; name: string; platform: Platform } };

export default async function LinksPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["q", "platform", "page"]);
  const result = await apiList<Page<LinkItem>>("/affiliate-links", new URLSearchParams(params));

  return (
    <AppShell
      admin={admin}
      current="/links"
      title="Links de afiliado"
      action={
        <Link className="button" href="/links/converter">
          Gerar links
        </Link>
      }
    >
      <form className="filters" action="/links" key={JSON.stringify(params)}>
        <div className="wide">
          <label htmlFor="q">Pesquisar por link, identificação ou produto</label>
          <input id="q" name="q" type="search" defaultValue={params.q} maxLength={200} />
        </div>
        <div>
          <label htmlFor="platform">Plataforma</label>
          <select id="platform" name="platform" defaultValue={params.platform ?? ""}>
            <option value="">Todas</option>
            {Object.entries(PLATFORM_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="filter-actions">
          <button type="submit">Filtrar</button>
          <Link href="/links">Limpar</Link>
        </div>
      </form>
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : result.items.length === 0 ? (
        <p>Nenhum link encontrado. Use Gerar links ou a página de cada produto.</p>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Link</th>
                <th>Identificação</th>
                <th>Produto</th>
                <th>Plataforma</th>
                <th>Cadastrado em</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((link) => (
                <tr key={link.id}>
                  <td className="break">
                    <a href={link.url} target="_blank" rel="noopener noreferrer">
                      {link.url}
                    </a>
                  </td>
                  <td>{link.label ?? <span className="muted">Sem identificação</span>}</td>
                  <td>
                    <Link href={`/produtos/${link.product.id}`}>{link.product.name}</Link>
                  </td>
                  <td>{PLATFORM_LABELS[link.product.platform]}</td>
                  <td>{formatDateTime(link.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {result && (
        <Pagination
          path="/links"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
