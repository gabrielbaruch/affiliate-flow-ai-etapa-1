import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import type { Category } from "@/modules/categories/types";
import { ItemForm } from "@/modules/imports/item-form";
import { type ImportItem, shortUrl } from "@/modules/imports/types";
import { FieldChecks } from "@/modules/products/field-checks";
import { PendingFields } from "@/modules/products/pending-fields";
import { PLATFORM_LABELS } from "@/modules/products/types";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";

export default async function ImportItemPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const [item, categories] = await Promise.all([
    apiGet<ImportItem>(`/imports/items/${id}`),
    apiGet<Category[]>("/categories"),
  ]);
  const url = item.product_url ?? item.affiliate_url ?? "";
  return (
    <AppShell
      admin={admin}
      current="/produtos"
      title={item.product?.name ?? item.name ?? "Completar produto"}
      action={<Link href="/produtos/importar">Voltar à importação</Link>}
    >
      <div className="narrow">
        <p>
          {PLATFORM_LABELS[item.platform]}
          {item.external_id && `, código ${item.external_id}`}.{" "}
          <a href={url} target="_blank" rel="noopener noreferrer" className="break-all">
            {shortUrl(url)}
          </a>
        </p>
        {item.status === "pending" && !item.product && (
          <p>
            <PendingFields fields={item.pending} />
          </p>
        )}
        <FieldChecks checks={item.field_checks} />
        {item.status === "pending" && <ItemForm item={item} categories={categories} />}
        {item.status === "discarded" && (
          <>
            <p className="notice">Este item foi descartado.</p>
            <ActionButton
              method="POST"
              path={`/imports/items/${id}/reopen`}
              label="Devolver à fila"
            />
          </>
        )}
        {item.status === "completed" && item.product && (
          <p className="ok">
            Concluído. <Link href={`/produtos/${item.product.id}`}>Ver produto</Link>
          </p>
        )}
      </div>
    </AppShell>
  );
}
