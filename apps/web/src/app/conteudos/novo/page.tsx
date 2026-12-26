import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { ContentEditor } from "@/modules/content/content-editor";
import { ProductChooser } from "@/modules/content/product-chooser";
import type { Provider } from "@/modules/content/types";
import type { Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";

export default async function NewContentPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const { product_id } = await pickParams(searchParams, ["product_id"]);
  if (!product_id) {
    return (
      <AppShell admin={admin} current="/conteudos" title="Criar conteúdo">
        <div className="narrow">
          <ProductChooser path="/conteudos/novo" />
        </div>
      </AppShell>
    );
  }
  const id = encodeURIComponent(product_id);
  const [product, providers] = await Promise.all([
    apiGet<Product>(`/products/${id}`),
    apiGet<Provider[]>(`/products/${id}/content-options`),
  ]);
  return (
    <AppShell admin={admin} current="/conteudos" title="Criar conteúdo">
      <p>
        Produto: <Link href={`/produtos/${product.id}`}>{product.name}</Link>. Escreva você mesmo ou
        gere variações e ajuste.
      </p>
      <ContentEditor key={product.id} productId={product.id} providers={providers} />
    </AppShell>
  );
}
