import { apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import type { Page } from "@/modules/products/types";
import { AutoRefresh } from "@/modules/publishing/auto-refresh";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";
import { Pagination } from "@/modules/shell/pagination";
import { isMoving, type Upload } from "@/modules/uploads/types";
import { UploadForm } from "@/modules/uploads/upload-form";
import { UploadList } from "@/modules/uploads/upload-list";

export default async function PublishVideoPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["page"]);
  const result = await apiList<Page<Upload>>("/uploads", new URLSearchParams(params));
  const uploads = result?.items ?? [];
  return (
    <AppShell
      admin={admin}
      current="/publicar"
      title="Publicar vídeo"
      action={<Link href="/publicar/limpeza">Limpeza automática</Link>}
    >
      <AutoRefresh active={uploads.some(isMoving)} />
      <p>Já tem o vídeo pronto? Envie aqui, escolha o produto e gere a descrição.</p>
      <UploadForm />
      <section className="block" aria-labelledby="sent-title">
        <h2 id="sent-title">Vídeos enviados</h2>
        {uploads.length === 0 ? (
          <p className="muted">Nenhum ainda.</p>
        ) : (
          <UploadList uploads={uploads} />
        )}
        {result && (
          <Pagination
            path="/publicar"
            params={params}
            page={result.page}
            pageSize={result.page_size}
            total={result.total}
          />
        )}
      </section>
    </AppShell>
  );
}
