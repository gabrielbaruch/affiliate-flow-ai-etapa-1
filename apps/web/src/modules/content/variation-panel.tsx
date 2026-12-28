"use client";

import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { SubmitButton } from "@/modules/shell/submit-button";

import { type ContentFields, type Provider, TEXT_LABELS } from "./types";

export type GeneratedDraft = ContentFields & { provider: string; model: string };

type Props = {
  productId: string;
  providers: Provider[];
  onUse: (fields: Partial<ContentFields>, whole?: GeneratedDraft) => void;
};

const PARTS = ["hook", "script", "cta", "caption", "hashtags"] as const;
const COUNT = 3;

export function VariationPanel({ productId, providers, onUse }: Props) {
  const [provider, setProvider] = useState(providers[0]?.key ?? "");
  const [drafts, setDrafts] = useState<GeneratedDraft[]>([]);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const models = providers.find(({ key }) => key === provider)?.models ?? [];
  const [model, setModel] = useState(models.find((m) => !m.unavailable_reason)?.key ?? "");
  const selected = models.find(({ key }) => key === model);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError(null);
    const result = await apiSend<ContentFields[]>("POST", `/products/${productId}/content-drafts`, {
      provider,
      model,
      tone: form.get("tone"),
      include_price: form.has("include_price"),
      count: COUNT,
      offset,
    });
    setPending(false);
    if (!result.ok) return setError(result.message);
    setDrafts(result.data.map((draft) => ({ ...draft, provider, model })));
    setOffset(offset + COUNT);
  }

  return (
    <section aria-labelledby="variations-title">
      <h2 id="variations-title">Gerar variações</h2>
      <form method="post" onSubmit={handleSubmit}>
        {providers.length > 1 && (
          <>
            <label htmlFor="provider">Gerador</label>
            <select
              id="provider"
              value={provider}
              onChange={(event) => {
                const next = providers.find(({ key }) => key === event.target.value);
                setProvider(event.target.value);
                setModel(next?.models.find((m) => !m.unavailable_reason)?.key ?? "");
              }}
            >
              {providers.map(({ key, label }) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </>
        )}
        <label htmlFor="model">Modelo de roteiro</label>
        <select
          id="model"
          value={model}
          onChange={(event) => setModel(event.target.value)}
          aria-describedby="model-hint"
          required
        >
          {models.map(({ key, label, unavailable_reason }) => (
            <option key={key} value={key} disabled={Boolean(unavailable_reason)}>
              {label}
              {unavailable_reason ? " (faltam características)" : ""}
            </option>
          ))}
        </select>
        <p className="hint" id="model-hint">
          {selected?.description}
        </p>
        <label htmlFor="tone">Tom</label>
        <select id="tone" name="tone" defaultValue="direct">
          <option value="direct">Direto</option>
          <option value="relaxed">Descontraído</option>
        </select>
        <label className="check">
          <input type="checkbox" name="include_price" />
          Citar o preço cadastrado
        </label>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <SubmitButton disabled={pending || !model}>
          {pending ? "Gerando…" : drafts.length ? "Gerar outras" : "Gerar variações"}
        </SubmitButton>
      </form>

      <ol className="variations">
        {drafts.map((draft, index) => (
          <li key={`${offset}-${index}`}>
            <div className="factor-head">
              <strong>Variação {offset - COUNT + index + 1}</strong>
              <button type="button" className="secondary" onClick={() => onUse(draft, draft)}>
                Usar tudo
              </button>
            </div>
            {PARTS.map((part) => {
              const value = draft[part];
              return (
                <details key={part} open={part === "hook"}>
                  <summary>{TEXT_LABELS[part]}</summary>
                  <p className="text">{Array.isArray(value) ? value.join(" ") : value}</p>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => onUse({ [part]: value })}
                  >
                    Usar {TEXT_LABELS[part].toLowerCase().replace("cta", "CTA")}
                  </button>
                </details>
              );
            })}
          </li>
        ))}
      </ol>
      <p className="hint">
        Os textos usam só nome, plataforma, categoria, características e, se você marcar, o preço.
      </p>
    </section>
  );
}
