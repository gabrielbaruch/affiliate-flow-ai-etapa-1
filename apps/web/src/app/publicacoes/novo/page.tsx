import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { ProductChooser } from "@/modules/content/product-chooser";
import type { ContentListItem } from "@/modules/content/types";
import { PostCreateForm } from "@/modules/posts/post-create-form";
import type { Page, Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import type { VideoJob } from "@/modules/videos/types";

export default async function NewPostPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const { product_id, content_id } = await pickParams(searchParams, ["product_id", "content_id"]);
  if (!product_id) {
    return (
      <AppShell admin={admin} current="/publicacoes" title="Preparar publicação">
        <div className="narrow">
          <ProductChooser path="/publicacoes/novo" />
        </div>
      </AppShell>
    );
  }
  const id = encodeURIComponent(product_id);
  const [product, contents, exports] = await Promise.all([
    apiGet<Product>(`/products/${id}`),
    apiGet<Page<ContentListItem>>(`/contents?product_id=${id}&page_size=100`),
    apiGet<Page<VideoJob>>(
      `/video-jobs?product_id=${id}&kind=export&status=succeeded&page_size=100`,
    ),
  ]);
  const jobs = exports.items.filter((job) => job.file_available);
  return (
    <AppShell admin={admin} current="/publicacoes" title="Preparar publicação">
      <div className="narrow">
        <p>
          Produto: <Link href={`/produtos/${product.id}`}>{product.name}</Link>. Depois de criar,
          você ajusta, revisa, aprova e baixa os arquivos para publicar por conta própria.
        </p>
        {jobs.length === 0 && (
          <p className="notice">
            Este produto ainda não tem MP4 final. Dá para criar o rascunho e escolher o vídeo depois.{" "}
            <Link href={`/videos?product_id=${product.id}`}>Ver vídeos do produto</Link>
          </p>
        )}
        {product.links.length === 0 && (
          <p className="notice">
            Este produto não tem link de afiliado.{" "}
            <Link href={`/produtos/${product.id}`}>Cadastrar link</Link>
          </p>
        )}
        <PostCreateForm
          productId={product.id}
          contents={contents.items}
          contentId={content_id}
          jobs={jobs}
          links={product.links}
        />
      </div>
    </AppShell>
  );
}
