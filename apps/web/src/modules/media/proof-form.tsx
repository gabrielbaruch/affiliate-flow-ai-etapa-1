"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { SubmitButton } from "@/modules/shell/submit-button";

import type { MediaDetail } from "./types";

function status(media: MediaDetail): string {
  if (media.license_expired) return "Licença vencida.";
  if (media.license_proven) {
    return media.proof_sent_at
      ? `Comprovada por documento enviado em ${formatDateTime(media.proof_sent_at)}.`
      : "Obra própria: vale a sua declaração.";
  }
  return media.proof_sent_at
    ? "A licença mudou depois do último comprovante. Envie um novo."
    : "Sem comprovante. Um áudio só pode ser usado como trilha depois do envio.";
}

export function ProofForm({ media }: { media: MediaDetail }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setPending(true);
    setError(null);
    const result = await apiSend("POST", `/media/${media.id}/license-proofs`, new FormData(form));
    setPending(false);
    if (!result.ok) return setError(result.message);
    form.reset();
    router.refresh();
  }

  return (
    <section aria-labelledby="proof-title" className="block">
      <h2 id="proof-title">Comprovante da licença</h2>
      <p className={media.license_proven ? "ok" : "muted"}>{status(media)}</p>
      {media.proof_sent_at && (
        <p>
          <a href={`/api/v1/media/${media.id}/license-proof`}>Baixar comprovante</a>
        </p>
      )}
      {!media.deleted_at && (
        <form method="post" onSubmit={handleSubmit}>
          <label htmlFor="proof">Recibo, contrato ou captura da página da licença</label>
          <input
            id="proof"
            name="file"
            type="file"
            accept="application/pdf,image/jpeg,image/png,image/webp"
            aria-describedby="proof-hint"
            required
          />
          <p className="hint" id="proof-hint">
            PDF ou imagem até 5 MB. O sistema guarda o documento, mas não confere a autenticidade.
          </p>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <SubmitButton className="secondary" disabled={pending}>
            {pending ? "Enviando…" : "Enviar comprovante"}
          </SubmitButton>
        </form>
      )}
    </section>
  );
}
