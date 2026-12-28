"use client";

import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { SubmitButton } from "@/modules/shell/submit-button";

import { ClaimsCheck } from "./claims-check";
import type { Landing } from "./types";

type Props = { landing: Landing; onSaved: (landing: Landing) => void };

export function SettingsForm({ landing, onSaved }: Props) {
  const [title, setTitle] = useState(landing.title);
  const [intro, setIntro] = useState(landing.intro);
  const [confirmed, setConfirmed] = useState(false);
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [pending, setPending] = useState(false);

  async function save(published: boolean) {
    setPending(true);
    setMessage(null);
    const result = await apiSend<Landing>("PUT", "/landing", {
      title,
      intro,
      published,
      claims_confirmed: confirmed,
    });
    setPending(false);
    if (!result.ok) {
      setNeedsConfirmation(result.message.includes("alertas"));
      return setMessage({ text: result.message, failed: true });
    }
    setNeedsConfirmation(false);
    setConfirmed(false);
    setMessage({
      text:
        published === landing.published
          ? "Textos salvos."
          : published
            ? "Página publicada."
            : "Página fora do ar.",
      failed: false,
    });
    onSaved(result.data);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    return save(landing.published);
  }

  return (
    <section aria-labelledby="settings-title">
      <h2 id="settings-title">{landing.published ? "Página no ar" : "Página fora do ar"}</h2>
      <p className="muted">
        {landing.published
          ? "Quem abrir o endereço /ofertas vê os produtos visíveis, sem login. As mudanças valem na hora."
          : "Só você vê a prévia. Publique quando os produtos estiverem conferidos."}
      </p>
      <form method="post" onSubmit={handleSubmit}>
        <label htmlFor="page-title">Título da página</label>
        <input
          id="page-title"
          value={title}
          onChange={(event) => {
            setTitle(event.target.value);
            setConfirmed(false);
          }}
          minLength={2}
          maxLength={80}
          required
        />
        <label htmlFor="page-intro">Apresentação, opcional</label>
        <textarea
          id="page-intro"
          rows={3}
          value={intro}
          onChange={(event) => {
            setIntro(event.target.value);
            setConfirmed(false);
          }}
          maxLength={400}
        />
        <p className="hint">
          O aviso de publicidade e de links de afiliado aparece sempre e não pode ser retirado.
        </p>
        {needsConfirmation && <ClaimsCheck checked={confirmed} onChange={setConfirmed} />}
        {message && (
          <p
            className={message.failed ? "form-error" : "ok"}
            role={message.failed ? "alert" : "status"}
          >
            {message.text}
          </p>
        )}
        <div className="row-actions">
          <SubmitButton disabled={pending}>
            Salvar textos
          </SubmitButton>
          <button
            type="button"
            className="secondary"
            disabled={pending}
            onClick={() => save(!landing.published)}
          >
            {landing.published ? "Tirar do ar" : "Publicar página"}
          </button>
        </div>
      </form>
    </section>
  );
}
