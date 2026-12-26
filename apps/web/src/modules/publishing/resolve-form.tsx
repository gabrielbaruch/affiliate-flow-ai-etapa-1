"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";

/** Quando a rede não respondeu, quem decide é a pessoa que olhou a conta. */
export function ResolveForm({ id }: { id: string }) {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function resolve(published: boolean) {
    const question = published
      ? "Você viu a publicação no perfil?"
      : "Você conferiu que ela NÃO está no perfil nem na caixa de entrada? O rascunho será liberado para um novo envio.";
    if (!window.confirm(question)) return;
    setPending(true);
    setError(null);
    const result = await apiSend("POST", `/publications/${id}/resolve`, {
      published,
      url: published ? url : "",
    });
    setPending(false);
    if (!result.ok) return setError(result.message);
    router.refresh();
  }

  return (
    <section aria-labelledby="resolve-title">
      <h2 id="resolve-title">O que você vê na rede?</h2>
      <label htmlFor="resolve-url">Endereço da publicação, se tiver</label>
      <input
        id="resolve-url"
        type="url"
        value={url}
        onChange={(event) => setUrl(event.target.value)}
        maxLength={500}
      />
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="row-actions">
        <button type="button" onClick={() => resolve(true)} disabled={pending}>
          Está publicada
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => resolve(false)}
          disabled={pending}
        >
          Não foi publicada
        </button>
      </div>
    </section>
  );
}
