import { formatPrice } from "@/lib/format";
import { PendingFields } from "@/modules/products/pending-fields";
import { PLATFORM_LABELS } from "@/modules/products/types";
import { ActionButton } from "@/modules/shell/action-button";
import Link from "@/modules/shell/link";

import { type ImportItem, shortUrl } from "./types";

export function ItemList({ items }: { items: ImportItem[] }) {
  return (
    <ul className="rows">
      {items.map((item) => {
        const url = shortUrl(item.product_url ?? item.affiliate_url ?? "");
        return (
          <li key={item.id}>
            <div>
              <Link href={`/produtos/importar/${item.id}`}>
                {item.product?.name ?? item.name ?? url}
              </Link>
              <p className="muted break">
                {PLATFORM_LABELS[item.platform]}
                {item.price && !item.product && `, ${formatPrice(item.price)}`}
                {(item.name || item.product) && `, ${url}`}
              </p>
              {item.status === "pending" && (
                <p>
                  {item.product ? (
                    <span className="ok">Pronto para adicionar o link ao produto existente</span>
                  ) : (
                    <PendingFields fields={item.pending} />
                  )}
                </p>
              )}
            </div>
            <div className="row-actions">
              {item.status === "pending" && (
                <ActionButton
                  method="POST"
                  path={`/imports/items/${item.id}/discard`}
                  label="Descartar"
                />
              )}
              {item.status === "discarded" && (
                <ActionButton
                  method="POST"
                  path={`/imports/items/${item.id}/reopen`}
                  label="Devolver à fila"
                />
              )}
              {item.status === "completed" && item.product && (
                <Link href={`/produtos/${item.product.id}`}>Ver produto</Link>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
