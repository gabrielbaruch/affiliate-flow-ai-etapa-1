import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import { CategoryManager } from "@/modules/categories/category-manager";
import type { Category } from "@/modules/categories/types";
import { AppShell } from "@/modules/shell/app-shell";

export default async function CategoriesPage() {
  const admin = await requireAdmin();
  const categories = await apiGet<Category[]>("/categories");
  return (
    <AppShell admin={admin} current="/categorias" title="Categorias">
      <CategoryManager categories={categories} />
    </AppShell>
  );
}
