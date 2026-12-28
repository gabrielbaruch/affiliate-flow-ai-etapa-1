import { apiFetch, apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import type { Product } from "@/modules/products/types";
import { AutoRefresh } from "@/modules/publishing/auto-refresh";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";
import { FilePanel } from "@/modules/uploads/file-panel";
import { PublishSteps } from "@/modules/uploads/publish-steps";
import { isMoving, type Upload } from "@/modules/uploads/types";

/** Nulo quando o produto foi excluído depois da escolha. */
async function productLinks(id: string): Promise<Product["links"] | null> {
  const response = await apiFetch(`/products/${id}`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Falha na API (HTTP ${response.status})`);
  const product: Product & { deleted_at?: string | null } = await response.json();
  return product.deleted_at ? null : product.links;
}

export default async function UploadPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const upload = await apiGet<Upload>(`/uploads/${encodeURIComponent((await params).id)}`);
  const links = upload.product ? await productLinks(upload.product.id) : [];
  return (
    <AppShell
      admin={admin}
      current="/publicar"
      title={upload.title}
      action={
        !upload.deleted_at && (
          <ActionButton
            method="DELETE"
            path={`/uploads/${upload.id}`}
            label="Excluir vídeo"
            confirm="Excluir este vídeo? O arquivo é apagado do disco e não há como desfazer."
            redirectTo="/publicar"
          />
        )
      }
    >
      <AutoRefresh active={!upload.deleted_at && isMoving(upload)} />
      {upload.deleted_at ? (
        <p className="notice">Este vídeo foi excluído e o arquivo não está mais guardado.</p>
      ) : (
        <div className="detail video-first">
          <FilePanel upload={upload} />
          <PublishSteps
            // Outro produto começa com os textos vazios e os links dele.
            key={upload.product?.id ?? "sem-produto"}
            upload={upload}
            links={links}
          />
        </div>
      )}
    </AppShell>
  );
}
