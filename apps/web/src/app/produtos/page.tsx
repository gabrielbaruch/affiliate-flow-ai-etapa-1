import Link from "@/modules/shell/link";

import { apiGet, apiList } from "@/lib/api-server";
import { parseDecimal } from "@/lib/format";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import type { Category } from "@/modules/categories/types";
import { ProductFilters } from "@/modules/products/product-filters";
import { ProductTable } from "@/modules/products/product-table";
import type { Page, Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

const DECIMALS = ["min_price", "max_price", "min_commission"];
const FILTERS = ["q", "platform", "category_id", "has_link", "deleted", ...DECIMALS];

export default async function ProductsPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, [...FILTERS, "sort", "page"]);
  const query = new URLSearchParams(params);
  for (const key of DECIMALS) {
    if (params[key]) query.set(key, parseDecimal(params[key]) ?? "");
  }
  const [categories, result] = await Promise.all([
    apiGet<Category[]>("/categories"),
    apiList<Page<Product>>("/products", query),
  ]);
  const filtered = FILTERS.some((key) => params[key]);

  return (
    <AppShell
      admin={admin}
      current="/produtos"
      title="Produtos"
      action={
        <div className="row-actions">
          <Link href="/produtos/importar">Importar</Link>
          <Link className="button" href="/produtos/novo">
            Cadastrar produto
          </Link>
        </div>
      }
    >
      <ProductFilters params={params} categories={categories} />
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido. Corrija ou limpe os filtros.
        </p>
      ) : result.items.length === 0 ? (
        <p>
          {filtered || result.page > 1
            ? "Nenhum produto encontrado com esses filtros."
            : "Nenhum produto cadastrado ainda."}
        </p>
      ) : (
        <>
          <p className="muted">
            {result.total === 1 ? "1 produto" : `${result.total} produtos`}
          </p>
          <ProductTable products={result.items} />
        </>
      )}
      {result && (
        <Pagination
          path="/produtos"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
