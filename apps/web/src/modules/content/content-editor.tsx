"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { SubmitButton } from "@/modules/shell/submit-button";

import { CopyButton } from "./copy-button";
import { type Content, type ContentFields, type Issue, type Provider, TEXT_LABELS } from "./types";
import { type GeneratedDraft, VariationPanel } from "./variation-panel";

type Props = { productId: string; providers: Provider[]; content?: Content };
type Draft = Omit<ContentFields, "hashtags"> & { hashtags: string };

const toDraft = (fields: ContentFields): Draft => ({
  title: fields.title,
  hook: fields.hook,
  script: fields.script,
  cta: fields.cta,
  caption: fields.caption,
  hashtags: fields.hashtags.join(" "),
});

const toFields = (draft: Draft): ContentFields => ({
  ...draft,
  hashtags: draft.hashtags.split(/[\s,]+/).filter(Boolean),
});

const EMPTY: Draft = { title: "", hook: "", script: "", cta: "", caption: "", hashtags: "" };
const TEXT_PARTS = [
  { name: "title", max: 200, rows: 1 },
  { name: "hook", max: 300, rows: 2 },
  { name: "script", max: 8000, rows: 16 },
  { name: "cta", max: 300, rows: 2 },
  { name: "caption", max: 2200, rows: 8 },
  { name: "hashtags", max: 1600, rows: 2 },
] as const;

export function ContentEditor({ productId, providers, content }: Props) {
  const router = useRouter();
  const saved = content ? toDraft(content.current) : EMPTY;
  const [draft, setDraft] = useState(saved);
  const [source, setSource] = useState<GeneratedDraft | null>(null);
  const [issues, setIssues] = useState<Issue[]>(content?.issues ?? []);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const changed = JSON.stringify(draft) !== JSON.stringify(saved);

  useEffect(() => {
    if (!changed || pending) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed, pending]);

  function change(values: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...values }));
    setConfirmed(false);
  }

  function applyGenerated(fields: Partial<ContentFields>, whole?: GeneratedDraft) {
    const { hashtags, ...texts } = fields;
    const values: Partial<Draft> = {};
    for (const { name } of TEXT_PARTS) {
      if (name === "hashtags") {
        if (hashtags) values.hashtags = hashtags.join(" ");
      } else if (texts[name] !== undefined) values[name] = texts[name];
    }
    change(values);
    if (whole) setSource(whole);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = toFields(draft);
    setPending(true);
    setError(null);
    if (!confirmed) {
      const review = await apiSend<Issue[]>("POST", "/content-reviews", {
        ...fields,
        product_id: productId,
      });
      if (!review.ok) {
        setPending(false);
        return setError(review.message);
      }
      setIssues(review.data);
      if (review.data.length) {
        setPending(false);
        return setError("Nada foi salvo ainda. Revise os alertas.");
      }
    }
    // Só conta como texto gerado se foi salvo sem nenhuma edição.
    const untouched = source && JSON.stringify(toDraft(source)) === JSON.stringify(draft);
    const result = content
      ? await apiSend<Content>("POST", `/contents/${content.id}/versions`, {
          ...fields,
          base_version: content.current_version,
          claims_confirmed: confirmed,
        })
      : await apiSend<Content>("POST", "/contents", {
          ...fields,
          product_id: productId,
          claims_confirmed: confirmed,
          ...(untouched ? { provider: source.provider, model: source.model } : {}),
        });
    if (!result.ok) {
      setPending(false);
      return setError(result.message);
    }
    if (!content) router.push(`/conteudos/${result.data.id}`);
    router.refresh();
  }

  return (
    <div className="detail">
      <form method="post" onSubmit={handleSubmit}>
        {TEXT_PARTS.map(({ name, max, rows }) => (
          <div key={name}>
            <div className="factor-head">
              <label htmlFor={`content-${name}`}>{TEXT_LABELS[name]}</label>
              {name !== "hashtags" && (
                <span className="hint">
                  {draft[name].length} de {max}
                </span>
              )}
            </div>
            <textarea
              id={`content-${name}`}
              rows={rows}
              maxLength={max}
              value={draft[name]}
              onChange={(event) => change({ [name]: event.target.value })}
              required={name === "title"}
            />
          </div>
        ))}
        <div className="row-actions copy">
          <CopyButton text={draft.script} label="Copiar roteiro" />
          <CopyButton
            text={[draft.caption, toFields(draft).hashtags.join(" ")].filter(Boolean).join("\n\n")}
            label="Copiar legenda e hashtags"
          />
        </div>

        {issues.length > 0 && (
          <div className="notice" role="alert">
            <strong>Trechos para revisar</strong>
            <ul>
              {issues.map((issue, index) => (
                <li key={index}>
                  {TEXT_LABELS[issue.field]}
                  {issue.excerpt && `, “${issue.excerpt}”`}: {issue.message}
                </li>
              ))}
            </ul>
            <label className="check">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(event) => setConfirmed(event.target.checked)}
              />
              Revisei os alertas: o que escrevi é verdade e posso comprovar.
            </label>
          </div>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <SubmitButton disabled={pending || !changed}>
          {pending ? "Salvando…" : content ? "Salvar nova versão" : "Salvar conteúdo"}
        </SubmitButton>
      </form>
      <VariationPanel productId={productId} providers={providers} onUse={applyGenerated} />
    </div>
  );
}
