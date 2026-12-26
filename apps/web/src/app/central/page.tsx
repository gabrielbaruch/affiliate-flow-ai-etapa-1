import { apiGet, apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { NETWORK_LABELS } from "@/modules/posts/types";
import type { Page } from "@/modules/products/types";
import { AutoRefresh } from "@/modules/publishing/auto-refresh";
import { NetworkSwitches } from "@/modules/publishing/network-switches";
import { PublicationTable } from "@/modules/publishing/publication-table";
import {
  type Central,
  FAILURES,
  MOVING,
  type Publication,
  type ReadyPost,
} from "@/modules/publishing/types";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";
import { Pagination } from "@/modules/shell/pagination";

export default async function CentralPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["situacao", "page"]);
  const failures = params.situacao === "falhas";
  const query = new URLSearchParams(params.page ? { page: params.page } : {});
  if (failures) FAILURES.forEach((status) => query.append("status", status));
  const [central, ready, result] = await Promise.all([
    apiGet<Central>("/publications/central"),
    apiGet<ReadyPost[]>("/publications/ready"),
    apiList<Page<Publication>>("/publications", query),
  ]);
  const publications = result?.items ?? [];
  const moving = publications.some(
    ({ status, scheduled }) => MOVING.includes(status) || (status === "waiting" && !scheduled),
  );

  return (
    <AppShell admin={admin} current="/central" title="Central de publicação">
      <AutoRefresh active={moving} />
      {!central.publisher_alive && (
        <p className="notice">
          O publicador está parado: nada será enviado até ele voltar. Ele demora alguns segundos
          para aparecer depois que o sistema liga.
        </p>
      )}
      <div className="columns">
        {central.networks.map((setting) => (
          <NetworkSwitches key={setting.network} setting={setting} />
        ))}
      </div>

      <h2>Prontos para publicar</h2>
      {ready.length === 0 ? (
        <p className="muted">
          Nenhum. Aprove um rascunho em <Link href="/publicacoes">Publicações</Link>.
        </p>
      ) : (
        <ul className="rows">
          {ready.map((post) => (
            <li key={post.id}>
              <div>
                <strong>{post.title}</strong> <span>({NETWORK_LABELS[post.network]})</span>
                <p className="muted break">
                  {post.product.name}. {post.caption.slice(0, 120)}
                  {post.caption.length > 120 && "…"} {post.hashtags.join(" ")}
                </p>
                <p className="break-all">
                  <a href={post.link_url} target="_blank" rel="noopener noreferrer">
                    {post.link_url}
                  </a>
                </p>
              </div>
              <Link className="button" href={`/central/publicar/${post.id}`}>
                Publicar
              </Link>
            </li>
          ))}
        </ul>
      )}

      <h2>{failures ? "Falhas e resultados incertos" : "Todas as publicações"}</h2>
      <p className="rows-inline">
        <Link href="/central">Todas</Link>
        <Link href="/central?situacao=falhas">Falhas e incertas</Link>
      </p>
      {publications.length === 0 ? (
        <p className="muted">Nenhuma.</p>
      ) : (
        <PublicationTable publications={publications} />
      )}
      {result && (
        <Pagination
          path="/central"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
