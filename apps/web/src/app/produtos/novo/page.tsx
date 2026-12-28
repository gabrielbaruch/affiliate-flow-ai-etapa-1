import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { StartForm } from "@/modules/ads/start-form";
import { requireAdmin } from "@/modules/auth/session";
import type { Category } from "@/modules/categories/types";
import { ProductForm } from "@/modules/products/product-form";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";

export default async function NewProductPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const { modo } = await pickParams(searchParams, ["modo"]);
  if (modo === "completo") {
    const categories = await apiGet<Category[]>("/categories");
    return (
      <AppShell admin={admin} current="/produtos" title="Cadastro completo">
        <div className="narrow">
          <ProductForm categories={categories} />
        </div>
      </AppShell>
    );
  }
  return (
    <AppShell admin={admin} current="/produtos" title="Criar anúncio">
      <div className="narrow">
        <StartForm />
        <p className="block">
          <Link href="/produtos/novo?modo=completo">Preencher o cadastro completo à mão</Link>
        </p>
      </div>
    </AppShell>
  );
}
