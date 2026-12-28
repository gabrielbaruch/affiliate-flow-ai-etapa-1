import Link from "@/modules/shell/link";

import { apiList } from "@/lib/api-server";
import { formatDateTime } from "@/lib/format";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";
import { type VideoListItem, videoPath } from "@/modules/videos/types";

export default async function VideosPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["q", "deleted", "product_id", "page"]);
  const result = await apiList<Page<VideoListItem>>("/videos", new URLSearchParams(params));

  return (
    <AppShell
      admin={admin}
      current="/videos"
      title="Vídeos"
      action={
        <>
          <Link href="/videos/tarefas">Tarefas e falhas</Link>
          <Link href="/videos/novo">Vídeo simples</Link>
          <Link className="button" href="/videos/estudio">
            Abrir estúdio
          </Link>
        </>
      }
    >
      <form className="filters" action="/videos" key={JSON.stringify(params)}>
        <div className="wide">
          <label htmlFor="q">Pesquisar em título e produto</label>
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
          <Link href="/videos">Limpar</Link>
        </div>
      </form>
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : result.items.length === 0 ? (
        <p>Nenhum vídeo encontrado.</p>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Vídeo</th>
                <th>Produto</th>
                <th className="number">Versão</th>
                <th>Atualizado em</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((video) => (
                <tr key={video.id}>
                  <td className="break">
                    <Link href={videoPath(video)}>{video.title}</Link>
                    {video.origin === "upload" && " (enviado pronto)"}
                    {video.version_label && ` (${video.version_label})`}
                  </td>
                  <td>
                    <Link href={`/produtos/${video.product.id}`}>{video.product.name}</Link>
                  </td>
                  <td className="number">{video.revision}</td>
                  <td>{formatDateTime(video.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {result && (
        <Pagination
          path="/videos"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
