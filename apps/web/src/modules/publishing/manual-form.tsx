"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { exportUrl, type Post } from "@/modules/posts/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import type { Publication } from "./types";

/** Para quem publica à mão: baixa o pacote e depois registra que publicou. */
export function ManualForm({ post }: { post: Post }) {
  const router = useRouter();
  const [requestKey] = useState(() => crypto.randomUUID());
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    const result = await apiSend<Publication>("POST", "/publications/manual", {
      request_key: requestKey,
      post_id: post.id,
      base_revision: post.revision,
      url,
    });
    if (!result.ok) {
      setPending(false);
      return setError(result.message);
    }
    router.push(`/central/${result.data.id}`);
  }

  return (
    <details>
      <summary>Prefiro publicar à mão</summary>
      <p>
        <a href={exportUrl([post.id])}>Baixar pacote (ZIP)</a>. Depois de publicar no aplicativo,
        registre aqui.
      </p>
      <form method="post" onSubmit={handleSubmit}>
        <label htmlFor="manual-url">Endereço da publicação, se tiver</label>
        <input
          id="manual-url"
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
        <SubmitButton className="secondary" disabled={pending}>
          Já publiquei: registrar
        </SubmitButton>
      </form>
    </details>
  );
}
