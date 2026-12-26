import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { formatDateTime } from "@/lib/format";
import { requireAdmin } from "@/modules/auth/session";
import { ContentEditor } from "@/modules/content/content-editor";
import type { Content, Provider, Version } from "@/modules/content/types";
import { VersionList } from "@/modules/content/version-list";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";

export default async function ContentPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const [content, versions] = await Promise.all([
    apiGet<Content>(`/contents/${id}`),
    apiGet<Version[]>(`/contents/${id}/versions`),
  ]);
  const providers = await apiGet<Provider[]>(`/products/${content.product.id}/content-options`);

  return (
    <AppShell
      admin={admin}
      current="/conteudos"
      title={content.title}
      action={
        content.deleted_at ? (
          <ActionButton method="POST" path={`/contents/${id}/restore`} label="Restaurar conteúdo" />
        ) : (
          <ActionButton
            method="DELETE"
            path={`/contents/${id}`}
            label="Excluir conteúdo"
            confirm="Excluir este conteúdo? Você poderá restaurá-lo depois."
            redirectTo="/conteudos"
          />
        )
      }
    >
      <p>
        Produto: <Link href={`/produtos/${content.product.id}`}>{content.product.name}</Link>.
        Versão {content.current_version}, salva em {formatDateTime(content.current.created_at)}.
      </p>
      {content.deleted_at ? (
        <p className="notice">Conteúdo excluído. Restaure para ver as versões e editar.</p>
      ) : (
        <>
          <p>
            <Link href={`/videos/novo?product_id=${content.product.id}&content_id=${content.id}`}>
              Criar vídeo com este conteúdo
            </Link>
          </p>
          <ContentEditor
            key={`${content.id}-${content.current_version}`}
            productId={content.product.id}
            providers={providers}
            content={content}
          />
          <VersionList
            contentId={content.id}
            versions={versions}
            providers={Object.fromEntries(providers.map(({ key, label }) => [key, label]))}
          />
        </>
      )}
    </AppShell>
  );
}
