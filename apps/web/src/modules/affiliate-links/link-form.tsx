"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { AffiliateLink } from "@/modules/products/types";
import { SubmitButton } from "@/modules/shell/submit-button";

type Props = { productId: string; link?: AffiliateLink; onDone?: () => void };

export function LinkForm({ productId, link, onDone }: Props) {
  const router = useRouter();
  const id = useId();
  const [url, setUrl] = useState(link?.url ?? "");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const urlChanged = url.trim() !== (link?.url ?? "");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const label = String(new FormData(element).get("label") ?? "").trim() || null;
    const body = urlChanged ? { label, url: url.trim(), official_confirmed: true } : { label };
    setPending(true);
    setError(null);
    const result = link
      ? await apiSend("PATCH", `/affiliate-links/${link.id}`, body)
      : await apiSend("POST", `/products/${productId}/affiliate-links`, body);
    setPending(false);
    if (!result.ok) return setError(result.message);
    element.reset();
    if (!link) setUrl("");
    onDone?.();
    router.refresh();
  }

  return (
    <form method="post" onSubmit={handleSubmit}>
      <label htmlFor={`${id}-url`}>Link oficial de afiliado</label>
      <input
        id={`${id}-url`}
        name="url"
        inputMode="url"
        value={url}
        onChange={(event) => setUrl(event.target.value)}
        maxLength={2048}
        placeholder="https://"
        required
      />
      <label htmlFor={`${id}-label`}>Identificação (opcional)</label>
      <input
        id={`${id}-label`}
        name="label"
        defaultValue={link?.label ?? ""}
        maxLength={80}
        placeholder="Ex.: Instagram"
      />
      {(!link || urlChanged) && (
        <label className="check">
          <input type="checkbox" required />
          Gerei este link na minha conta do programa oficial de afiliados.
        </label>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <SubmitButton disabled={pending}>
        {pending ? "Salvando…" : link ? "Salvar link" : "Adicionar link"}
      </SubmitButton>
    </form>
  );
}
