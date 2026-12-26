import Link from "@/modules/shell/link";

import type { Product } from "@/modules/products/types";

import { MediaGrid } from "./media-grid";

export function MediaSection({ product }: { product: Product }) {
  return (
    <section aria-labelledby="media-title">
      <h2 id="media-title">Mídia autorizada</h2>
      {product.media.length === 0 && <p className="muted">Nenhuma mídia associada.</p>}
      <MediaGrid items={product.media} />
      {!product.deleted_at && (
        <Link href={`/midia/nova?product_id=${product.id}`}>Enviar mídia para este produto</Link>
      )}
    </section>
  );
}
