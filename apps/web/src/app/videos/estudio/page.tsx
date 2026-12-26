import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { ProductChooser } from "@/modules/content/product-chooser";
import type { Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { StudioForm } from "@/modules/studio/studio-form";
import type { StudioAnalysis } from "@/modules/studio/types";
import type { VideoTemplate } from "@/modules/videos/types";

export default async function StudioPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const { product_id } = await pickParams(searchParams, ["product_id"]);
  if (!product_id) {
    return (
      <AppShell admin={admin} current="/videos" title="Estúdio de vídeo">
        <div className="narrow">
          <ProductChooser path="/videos/estudio" />
        </div>
      </AppShell>
    );
  }
  const id = encodeURIComponent(product_id);
  const [product, analysis, templates] = await Promise.all([
    apiGet<Product>(`/products/${id}`),
    apiGet<StudioAnalysis>(`/products/${id}/studio`),
    apiGet<VideoTemplate[]>("/video-templates"),
  ]);
  return (
    <AppShell admin={admin} current="/videos" title="Estúdio de vídeo">
      <div className="narrow">
        <p>
          Produto: <Link href={`/produtos/${product.id}`}>{product.name}</Link>. O estúdio escreve o
          roteiro só com o que está no cadastro, monta as cenas com as suas mídias e abre o vídeo no
          editor para você revisar.
        </p>
        <h2>O que há para usar</h2>
        <ul>
          <li>Características no cadastro: {analysis.features}</li>
          <li>Imagens com licença válida: {analysis.images}</li>
          <li>Vídeos com licença válida: {analysis.clips}</li>
        </ul>
        {analysis.missing.length > 0 && (
          <div className="notice">
            <strong>O vídeo fica melhor com</strong>
            <ul>
              {analysis.missing.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <Link href={`/midia/nova?product_id=${product.id}`}>Enviar mídia</Link>{" "}
            <Link href={`/produtos/${product.id}/editar`}>Editar produto</Link>
          </div>
        )}
        <StudioForm productId={product.id} analysis={analysis} templates={templates} />
        <details>
          <summary>Recursos usados pelo estúdio</summary>
          <ul>
            {analysis.capabilities.map(({ kind, label, unavailable_reason }) => (
              <li key={`${kind}-${label}`}>
                <strong>{kind}:</strong> {label}.{unavailable_reason && ` ${unavailable_reason}`}
              </li>
            ))}
          </ul>
        </details>
      </div>
    </AppShell>
  );
}
