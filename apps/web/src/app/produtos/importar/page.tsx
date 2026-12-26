import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { BatchList } from "@/modules/imports/batch-list";
import { ImportForm } from "@/modules/imports/import-form";
import { ItemList } from "@/modules/imports/item-list";
import { ReadyPanel } from "@/modules/imports/ready-panel";
import type { Batch, ImportItem } from "@/modules/imports/types";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";
import { Pagination } from "@/modules/shell/pagination";

const PATH = "/produtos/importar";
const VIEWS = [
  ["pending", "Na fila"],
  ["completed", "Concluídos"],
  ["discarded", "Descartados"],
  ["all", "Todos"],
] as const;

export default async function ImportProductsPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["status", "batch_id", "page"]);
  const view = params.status ?? "pending";
  const query = new URLSearchParams(params);
  if (view === "all") query.delete("status");
  else query.set("status", view);
  const [items, ready, batches] = await Promise.all([
    apiGet<Page<ImportItem>>(`/imports/items?${query}`),
    apiGet<Page<ImportItem>>("/imports/items?ready=true&page_size=1"),
    apiGet<Page<Batch>>("/imports?page_size=10"),
  ]);
  return (
    <AppShell
      admin={admin}
      current="/produtos"
      title="Importar produtos"
      action={<Link href="/produtos">Voltar aos produtos</Link>}
    >
      <ImportForm />
      <section className="block" aria-labelledby="queue-title">
        <h2 id="queue-title">Endereços importados</h2>
        <p className="muted">
          Com nome e preço preenchidos, o endereço vira produto. O que faltar continua marcado como
          pendente.
        </p>
        <nav className="presets" aria-label="Situação">
          {VIEWS.map(([value, label]) => (
            <Link
              key={value}
              href={`${PATH}?status=${value}`}
              aria-current={value === view && !params.batch_id ? "page" : undefined}
            >
              {label}
            </Link>
          ))}
        </nav>
        {params.batch_id && <p className="notice">Mostrando só uma importação.</p>}
        {view === "pending" && <ReadyPanel ready={ready.total} />}
        {items.items.length ? (
          <ItemList items={items.items} />
        ) : (
          <p>{view === "pending" ? "A fila está vazia." : "Nenhum item."}</p>
        )}
        <Pagination
          path={PATH}
          params={params}
          page={items.page}
          pageSize={items.page_size}
          total={items.total}
        />
      </section>
      <section className="block" aria-labelledby="batches-title">
        <h2 id="batches-title">Últimas importações</h2>
        <BatchList batches={batches.items} />
      </section>
    </AppShell>
  );
}
