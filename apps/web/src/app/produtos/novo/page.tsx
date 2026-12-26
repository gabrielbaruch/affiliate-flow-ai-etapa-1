import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import type { Category } from "@/modules/categories/types";
import { ProductForm } from "@/modules/products/product-form";
import { AppShell } from "@/modules/shell/app-shell";

export default async function NewProductPage() {
  const admin = await requireAdmin();
  const categories = await apiGet<Category[]>("/categories");
  return (
    <AppShell admin={admin} current="/produtos" title="Cadastrar produto">
      <div className="narrow">
        <ProductForm categories={categories} />
      </div>
    </AppShell>
  );
}
