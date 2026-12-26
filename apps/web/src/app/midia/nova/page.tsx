import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { MediaForm } from "@/modules/media/media-form";
import type { Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";

export default async function NewMediaPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const { product_id } = await pickParams(searchParams, ["product_id"]);
  const product = product_id
    ? await apiGet<Product>(`/products/${encodeURIComponent(product_id)}`)
    : null;
  return (
    <AppShell admin={admin} current="/midia" title="Enviar mídia">
      <div className="narrow">
        <MediaForm initialProducts={product ? [{ id: product.id, name: product.name }] : []} />
      </div>
    </AppShell>
  );
}
