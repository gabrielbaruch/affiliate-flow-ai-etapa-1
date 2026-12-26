"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";

type Props = { products: { id: string; name: string }[] };

/** Escolhe produtos sem link e abre os pedidos de conversão. */
export function ProductChooser({ products }: Props) {
  const router = useRouter();
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const all = chosen.length === products.length;

  function toggle(id: string) {
    setChosen(chosen.includes(id) ? chosen.filter((other) => other !== id) : [...chosen, id]);
  }

  async function handleClick() {
    setPending(true);
    setError(null);
    const result = await apiSend("POST", "/conversions", { product_ids: chosen });
    setPending(false);
    if (!result.ok) return setError(result.message);
    setChosen([]);
    router.refresh();
  }

  return (
    <>
      {products.length > 1 && (
        <button
          type="button"
          className="secondary"
          onClick={() => setChosen(all ? [] : products.map(({ id }) => id))}
        >
          {all ? "Desmarcar todos" : "Marcar todos"}
        </button>
      )}
      <ul className="rows">
        {products.map(({ id, name }) => (
          <li key={id}>
            <label className="check">
              <input type="checkbox" checked={chosen.includes(id)} onChange={() => toggle(id)} />
              {name}
            </label>
          </li>
        ))}
      </ul>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <button type="button" onClick={handleClick} disabled={pending || chosen.length === 0}>
        {pending ? "Separando…" : `Separar para converter (${chosen.length})`}
      </button>
    </>
  );
}
