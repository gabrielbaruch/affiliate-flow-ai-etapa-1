import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { formatDateTime } from "@/lib/format";
import { LinkSection } from "@/modules/affiliate-links/link-section";
import { requireAdmin } from "@/modules/auth/session";
import type { Category } from "@/modules/categories/types";
import { type ChangeEvent, HistoryList } from "@/modules/history/history-list";
import { ContentSection } from "@/modules/content/content-section";
import type { ContentListItem } from "@/modules/content/types";
import { MediaSection } from "@/modules/media/media-section";
import { FieldChecks } from "@/modules/products/field-checks";
import { PendingFields } from "@/modules/products/pending-fields";
import { ProductForm } from "@/modules/products/product-form";
import { ScoreBreakdown } from "@/modules/products/score-breakdown";
import type { Page, Product } from "@/modules/products/types";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";
import { PostSection } from "@/modules/posts/post-section";
import type { PostListItem } from "@/modules/posts/types";
import type { VideoListItem } from "@/modules/videos/types";
import { VideoSection } from "@/modules/videos/video-section";

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const [product, categories, history] = await Promise.all([
    apiGet<Product>(`/products/${id}`),
    apiGet<Category[]>("/categories"),
    apiGet<Page<ChangeEvent>>(`/history?product_id=${id}&page_size=10`),
  ]);

  const [contents, videos, posts] = product.deleted_at
    ? [null, null, null]
    : await Promise.all([
        apiGet<Page<ContentListItem>>(`/contents?product_id=${id}&page_size=10`),
        apiGet<Page<VideoListItem>>(`/videos?product_id=${id}&page_size=10`),
        apiGet<Page<PostListItem>>(`/post-drafts?product_id=${id}&page_size=10`),
      ]);

  const hasValues = product.price !== null || product.commission_percent !== null;
  return (
    <AppShell
      admin={admin}
      current="/produtos"
      title={product.name}
      action={
        product.deleted_at ? (
          <ActionButton method="POST" path={`/products/${id}/restore`} label="Restaurar produto" />
        ) : (
          <ActionButton
            method="DELETE"
            path={`/products/${id}`}
            label="Excluir produto"
            confirm="Excluir este produto? Você poderá restaurá-lo depois."
            redirectTo="/produtos"
          />
        )
      }
    >
      {product.deleted_at && (
        <p className="notice">
          Produto excluído em {formatDateTime(product.deleted_at)}. Restaure para editar.
        </p>
      )}
      {product.similar.length > 0 && (
        <p className="notice">
          Pode ser repetido: há outro produto com este nome na mesma loja.{" "}
          {product.similar.map(({ id }, index) => (
            <Link key={id} href={`/produtos/${id}`}>
              Abrir o outro{product.similar.length > 1 && ` (${index + 1})`}{" "}
            </Link>
          ))}
        </p>
      )}
      {!product.deleted_at && (
        <p>
          <Link className="button" href={`/produtos/${id}/anuncio`}>
            Criar anúncio
          </Link>
        </p>
      )}
      <div className="detail">
        <div>
          {!product.deleted_at && (
            <section aria-labelledby="data-title">
              <h2 id="data-title">Dados do produto</h2>
              <ProductForm product={product} categories={categories} />
            </section>
          )}
          <LinkSection product={product} />
          <MediaSection product={product} />
          {contents && <ContentSection productId={product.id} contents={contents} />}
          {videos && <VideoSection productId={product.id} videos={videos} />}
          {posts && <PostSection productId={product.id} posts={posts} />}
        </div>
        <div>
          <ScoreBreakdown score={product.score} />
          <section aria-labelledby="checked-title">
            <h2 id="checked-title">Conferência dos valores</h2>
            <p>
              {hasValues
                ? `Preço e comissão conferidos em ${formatDateTime(product.values_checked_at)}.`
                : "Preço e comissão não informados. Não são necessários para criar o anúncio."}
            </p>
            <p>
              <PendingFields fields={product.pending} />
            </p>
            <FieldChecks checks={product.field_checks} />
            {/* Link curto no lugar da página: abrir contaria como clique no link de afiliado. */}
            {!product.external_id.startsWith("link/") && (
              <p>
                <a href={product.product_url} target="_blank" rel="noopener noreferrer">
                  Abrir a página do produto
                </a>
              </p>
            )}
            {!product.deleted_at && hasValues && (
              <ActionButton
                method="POST"
                path={`/products/${id}/confirm-values`}
                label="Conferi, nada mudou"
              />
            )}
          </section>
          <section aria-labelledby="history-title">
            <h2 id="history-title">Histórico</h2>
            <HistoryList events={history.items} />
            {history.total > history.items.length && (
              <Link href={`/historico?product_id=${id}`}>Ver todas as alterações</Link>
            )}
          </section>
        </div>
      </div>
    </AppShell>
  );
}
