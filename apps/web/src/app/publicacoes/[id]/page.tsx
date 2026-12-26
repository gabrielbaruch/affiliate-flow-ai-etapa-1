import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import { PostEditor } from "@/modules/posts/post-editor";
import { NETWORK_LABELS, type Post } from "@/modules/posts/types";
import type { Page, Product } from "@/modules/products/types";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";
import type { VideoJob } from "@/modules/videos/types";

export default async function PostPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const post = await apiGet<Post>(`/post-drafts/${id}`);
  const [product, exports] = await Promise.all([
    apiGet<Product>(`/products/${post.product.id}`),
    apiGet<Page<VideoJob>>(
      `/video-jobs?product_id=${post.product.id}&kind=export&status=succeeded&page_size=100`,
    ),
  ]);

  return (
    <AppShell
      admin={admin}
      current="/publicacoes"
      title={`${NETWORK_LABELS[post.network]}: ${post.title}`}
      action={
        post.deleted_at ? (
          <ActionButton
            method="POST"
            path={`/post-drafts/${id}/restore`}
            label="Restaurar rascunho"
          />
        ) : (
          <ActionButton
            method="DELETE"
            path={`/post-drafts/${id}`}
            label="Excluir rascunho"
            confirm="Excluir este rascunho? Você poderá restaurá-lo depois."
            redirectTo="/publicacoes"
          />
        )
      }
    >
      <p>
        Produto: <Link href={`/produtos/${post.product.id}`}>{post.product.name}</Link>. Versão{" "}
        {post.revision}.
        {post.content_id && (
          <>
            {" "}
            <Link href={`/conteudos/${post.content_id}`}>Ver conteúdo de origem</Link>
          </>
        )}
      </p>
      {post.deleted_at ? (
        <p className="notice">Rascunho excluído. Restaure para editar ou exportar.</p>
      ) : (
        <PostEditor
          key={post.id}
          post={post}
          jobs={exports.items.filter((job) => job.file_available)}
          links={product.links}
        />
      )}
    </AppShell>
  );
}
