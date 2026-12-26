"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import Link from "@/modules/shell/link";

import type { ReadyResult } from "./types";

/** Cadastra de uma vez os itens que já têm nome e preço. */
export function ReadyPanel({ ready }: { ready: number }) {
  const router = useRouter();
  const [confirmed, setConfirmed] = useState(false);
  const [result, setResult] = useState<ReadyResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function handleClick() {
    setPending(true);
    setError(null);
    const response = await apiSend<ReadyResult>("POST", "/imports/items/complete-ready", {
      official_confirmed: confirmed,
    });
    setPending(false);
    if (!response.ok) return setError(response.message);
    setResult(response.data);
    router.refresh();
  }

  if (ready === 0 && !result) return null;
  return (
    <div className="block">
      {ready > 0 && (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(event) => setConfirmed(event.target.checked)}
            />
            Os links de afiliado desta fila foram gerados por mim no programa oficial. Sem marcar, os
            itens com link continuam na fila.
          </label>
          <button type="button" onClick={handleClick} disabled={pending}>
            {pending ? "Cadastrando…" : `Cadastrar prontos (${ready})`}
          </button>
        </>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {result && (
        <div role="status">
          <p className={result.completed ? "ok" : "muted"}>
            Concluídos: {result.completed}.
            {result.remaining > 0 && ` Restam ${result.remaining}: clique de novo para continuar.`}
          </p>
          {result.failures.length > 0 && (
            <ul>
              {result.failures.map((failure) => (
                <li key={failure.id}>
                  <Link href={`/produtos/importar/${failure.id}`}>{failure.label}</Link>:{" "}
                  {failure.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
