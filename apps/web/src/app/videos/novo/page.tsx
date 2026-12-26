import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { ProductChooser } from "@/modules/content/product-chooser";
import type { ContentListItem } from "@/modules/content/types";
import type { Page, Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import type { VideoTemplate } from "@/modules/videos/types";
import { VideoCreateForm } from "@/modules/videos/video-create-form";

export default async function NewVideoPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const { product_id, content_id } = await pickParams(searchParams, ["product_id", "content_id"]);
  if (!product_id) {
    return (
      <AppShell admin={admin} current="/videos" title="Criar vídeo">
        <div className="narrow">
          <ProductChooser path="/videos/novo" />
        </div>
      </AppShell>
    );
  }
  const id = encodeURIComponent(product_id);
  const [product, contents, templates] = await Promise.all([
    apiGet<Product>(`/products/${id}`),
    apiGet<Page<ContentListItem>>(`/contents?product_id=${id}&page_size=100`),
    apiGet<VideoTemplate[]>("/video-templates"),
  ]);
  const usable = product.media.filter((item) => item.kind !== "audio" && !item.license_expired);
  return (
    <AppShell admin={admin} current="/videos" title="Criar vídeo">
      <div className="narrow">
        <p>
          Produto: <Link href={`/produtos/${product.id}`}>{product.name}</Link>. As cenas são
          montadas neste computador, com o texto escolhido e as mídias do produto. Depois você ajusta
          tudo no editor.
        </p>
        <p className={usable.length ? "muted" : "notice"}>
          {usable.length
            ? `Imagens e vídeos com licença válida: ${usable.length}.`
            : "Este produto não tem imagem nem vídeo com licença válida. As cenas sairão com fundo liso."}{" "}
          <Link href={`/midia/nova?product_id=${product.id}`}>Enviar mídia</Link>
        </p>
        <VideoCreateForm
          productId={product.id}
          contents={contents.items}
          contentId={content_id}
          templates={templates}
        />
      </div>
    </AppShell>
  );
}
