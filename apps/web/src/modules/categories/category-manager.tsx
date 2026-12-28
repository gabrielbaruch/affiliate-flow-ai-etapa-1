"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { ActionButton } from "@/modules/shell/action-button";
import { SubmitButton } from "@/modules/shell/submit-button";

import type { Category } from "./types";

function CategoryForm({ category, onDone }: { category?: Category; onDone?: () => void }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const id = `category-${category?.id ?? "new"}`;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const body = { name: String(new FormData(element).get("name")) };
    setPending(true);
    setError(null);
    const result = category
      ? await apiSend("PATCH", `/categories/${category.id}`, body)
      : await apiSend("POST", "/categories", body);
    setPending(false);
    if (!result.ok) return setError(result.message);
    element.reset();
    onDone?.();
    router.refresh();
  }

  return (
    <form method="post" onSubmit={handleSubmit}>
      <label htmlFor={id}>{category ? "Novo nome" : "Nova categoria"}</label>
      <input id={id} name="name" defaultValue={category?.name} minLength={2} maxLength={80} required />
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <SubmitButton disabled={pending}>
        {category ? "Salvar nome" : "Criar categoria"}
      </SubmitButton>
    </form>
  );
}

export function CategoryManager({ categories }: { categories: Category[] }) {
  const [editing, setEditing] = useState<string | null>(null);
  return (
    <div className="narrow">
      <CategoryForm />
      {categories.length === 0 && <p className="muted">Nenhuma categoria cadastrada.</p>}
      <ul className="rows">
        {categories.map((category) => (
          <li key={category.id}>
            {editing === category.id ? (
              <CategoryForm category={category} onDone={() => setEditing(null)} />
            ) : (
              <div>
                <strong>{category.name}</strong>
                <p className="muted">
                  {category.product_count === 1
                    ? "1 produto"
                    : `${category.product_count} produtos`}
                </p>
              </div>
            )}
            <div className="row-actions">
              <button
                type="button"
                className="secondary"
                onClick={() => setEditing(editing === category.id ? null : category.id)}
              >
                {editing === category.id ? "Cancelar" : "Renomear"}
              </button>
              <ActionButton
                method="DELETE"
                path={`/categories/${category.id}`}
                label="Excluir"
                confirm={`Excluir a categoria "${category.name}"?`}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
