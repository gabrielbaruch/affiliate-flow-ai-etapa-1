"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { parseDecimal, toInput } from "@/lib/format";
import { ProductPicker } from "@/modules/products/product-picker";
import type { Page } from "@/modules/products/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import { type Entry, SOURCE_LABELS, type VideoOption } from "./types";

type Chosen = { id: string; name: string };
const COUNTS = [
  ["views", "Visualizações"],
  ["clicks", "Cliques"],
  ["sales", "Vendas"],
] as const;

/** Aceita "1.500". O que não for número inteiro segue como está e a API recusa. */
function parseCount(raw: string): string | null {
  const text = raw.trim();
  return /^\d{1,3}(\.\d{3})+$/.test(text) ? text.replaceAll(".", "") : text || null;
}

export function EntryForm({ entry, today }: { entry?: Entry; today: string }) {
  const router = useRouter();
  const [product, setProduct] = useState<Chosen | null>(entry?.product ?? null);
  const [videoId, setVideoId] = useState(entry?.video?.id ?? "");
  const [videos, setVideos] = useState<VideoOption[]>([]);
  const [similar, setSimilar] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, setPending] = useState(false);
  const productId = product?.id;

  useEffect(() => {
    if (!productId) return;
    let current = true;
    apiSend<Page<VideoOption>>("GET", `/videos?product_id=${productId}&page_size=100`).then(
      (result) => current && setVideos(result.ok ? result.data.items : []),
    );
    return () => {
      current = false;
    };
  }, [productId]);

  function choose(next: Chosen | null) {
    setProduct(next);
    setVideos([]);
    setVideoId("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const text = (name: string) => String(data.get(name) ?? "");
    setPending(true);
    setMessage(null);
    const result = await apiSend<Entry>(
      entry ? "PUT" : "POST",
      entry ? `/analytics/entries/${entry.id}` : "/analytics/entries",
      {
        occurred_on: text("occurred_on"),
        source: text("source"),
        product_id: product?.id ?? null,
        video_id: videoId || null,
        ...Object.fromEntries(COUNTS.map(([name]) => [name, parseCount(text(name))])),
        commission: parseDecimal(text("commission")),
        evidence: text("evidence") || null,
        similar_confirmed: data.has("similar_confirmed"),
      },
    );
    setPending(false);
    if (!result.ok) {
      setSimilar(result.fields?.includes("similar_confirmed") ?? false);
      return setMessage({ ok: false, text: result.message });
    }
    setSimilar(false);
    setMessage({ ok: true, text: ["Registro salvo.", ...result.data.warnings].join(" ") });
    if (!entry) {
      for (const name of [...COUNTS.map(([count]) => count), "commission", "evidence"]) {
        const field = form.elements.namedItem(name);
        if (field instanceof HTMLInputElement) field.value = "";
      }
    }
    router.refresh();
  }

  const listed = videos.some((video) => video.id === videoId);
  return (
    <form method="post" onSubmit={handleSubmit} className="narrow">
      <div className="columns">
        <div>
          <label htmlFor="occurred_on">Data</label>
          <input
            id="occurred_on"
            name="occurred_on"
            type="date"
            defaultValue={entry?.occurred_on ?? today}
            max={today}
            required
          />
        </div>
        <div>
          <label htmlFor="source">Onde você viu os números</label>
          <select id="source" name="source" defaultValue={entry?.source ?? ""} required>
            <option value="" disabled>
              Escolha
            </option>
            {Object.entries(SOURCE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <fieldset>
        <legend>Produto e vídeo (opcional)</legend>
        {product ? (
          <>
            <p className="rows-inline">
              <strong>{product.name}</strong>
              <button type="button" className="secondary" onClick={() => choose(null)}>
                Trocar produto
              </button>
            </p>
            <label htmlFor="video">Vídeo</label>
            <select id="video" value={videoId} onChange={(event) => setVideoId(event.target.value)}>
              <option value="">Não sei ou não se aplica</option>
              {entry?.video && videoId === entry.video.id && !listed && (
                <option value={entry.video.id}>{entry.video.title}</option>
              )}
              {videos.map((video) => (
                <option key={video.id} value={video.id}>
                  {video.title}
                </option>
              ))}
            </select>
          </>
        ) : (
          <ProductPicker exclude={[]} onPick={choose} label="Produto" />
        )}
        <p className="hint">
          Escolha só o que você consegue comprovar. Sem produto, o número entra nos totais como não
          identificado.
        </p>
      </fieldset>

      <fieldset>
        <legend>Números do dia</legend>
        <p className="hint">
          Informe apenas o que aconteceu nesta data, não o total acumulado do vídeo. Deixe em branco
          o que você não sabe. Zero quer dizer que você conferiu e não houve nenhum.
        </p>
        <div className="columns">
          {COUNTS.map(([name, label]) => (
            <div key={name}>
              <label htmlFor={name}>{label}</label>
              <input
                id={name}
                name={name}
                inputMode="numeric"
                defaultValue={entry?.[name] ?? ""}
                autoComplete="off"
              />
            </div>
          ))}
          <div>
            <label htmlFor="commission">Comissão (R$)</label>
            <input
              id="commission"
              name="commission"
              inputMode="decimal"
              defaultValue={toInput(entry?.commission)}
              autoComplete="off"
            />
          </div>
        </div>
      </fieldset>

      <label htmlFor="evidence">Evidência</label>
      <input
        id="evidence"
        name="evidence"
        maxLength={300}
        defaultValue={entry?.evidence ?? ""}
        aria-describedby="evidence-hint"
      />
      <p className="hint" id="evidence-hint">
        Por exemplo: número do pedido, nome do relatório ou código do link. Obrigatória para ligar
        venda ou comissão a um produto. Não escreva dados do comprador.
      </p>
      {similar && (
        <label className="check">
          <input type="checkbox" name="similar_confirmed" />
          Não é o mesmo registro. Pode gravar.
        </label>
      )}
      {message && (
        <p className={message.ok ? "ok" : "form-error"} role={message.ok ? "status" : "alert"}>
          {message.text}
        </p>
      )}
      <SubmitButton disabled={pending}>
        {pending ? "Salvando…" : "Salvar registro"}
      </SubmitButton>
    </form>
  );
}
