"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { MediaPicker } from "@/modules/media/media-picker";
import type { Media, ProductRef } from "@/modules/media/types";
import { ProductPicker } from "@/modules/products/product-picker";
import type { VideoTemplate } from "@/modules/videos/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import type { StudioAnalysis, StudioCreated } from "./types";
import { isShort } from "./duration";
import { VoiceField } from "./voice-field";

type Props = { productId: string; analysis: StudioAnalysis; templates: VideoTemplate[] };

export function StudioForm({ productId, analysis, templates }: Props) {
  const router = useRouter();
  const usable = analysis.styles.filter((style) => !style.unavailable_reason);
  const [styleKey, setStyleKey] = useState(usable[0]?.key ?? "");
  const [voice, setVoice] = useState<string | null>(
    analysis.voice.unavailable_reason ? null : (analysis.voice.voices[0]?.key ?? null),
  );
  const [speed, setSpeed] = useState(105);
  const [target, setTarget] = useState(30);
  const [other, setOther] = useState<ProductRef | null>(null);
  const [before, setBefore] = useState<Media | null>(null);
  const [after, setAfter] = useState<Media | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const style = analysis.styles.find(({ key }) => key === styleKey);
  const estimate = (voice ? style?.estimates : style?.silent_estimates)?.[target] ?? target;
  const noMedia = analysis.images + analysis.clips === 0 && style?.needs !== "evidence";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "");
    setPending(true);
    setError(null);
    const result = await apiSend<StudioCreated>("POST", "/studio/videos", {
      product_id: productId,
      style: styleKey,
      target_seconds: target,
      template: text("template") || null,
      voice,
      voice_speed: voice ? speed : undefined,
      versions: Number(form.get("versions")),
      inputs: {
        name: text("name"),
        situation: text("situation"),
        include_price: form.has("include_price"),
        compare_product_id: style?.needs === "compare" ? (other?.id ?? null) : null,
        compare_name: text("compare_name") || null,
        before_media_id: style?.needs === "evidence" ? (before?.id ?? null) : null,
        after_media_id: style?.needs === "evidence" ? (after?.id ?? null) : null,
        evidence_note: text("evidence_note"),
        evidence_confirmed: form.has("evidence_confirmed"),
      },
    });
    if (!result.ok) {
      setPending(false);
      return setError(result.message);
    }
    const [first] = result.data.videos;
    if (first) router.push(`/videos/${first.id}`);
  }

  if (!style) {
    return <p className="notice">Complete o cadastro do produto para usar o estúdio.</p>;
  }
  return (
    <form method="post" onSubmit={handleSubmit}>
      <h2>Como será o vídeo</h2>
      <label htmlFor="style">Estilo</label>
      <select
        id="style"
        value={styleKey}
        onChange={(event) => setStyleKey(event.target.value)}
        aria-describedby="style-hint"
      >
        {analysis.styles.map(({ key, label, unavailable_reason }) => (
          <option key={key} value={key} disabled={!!unavailable_reason}>
            {label}
          </option>
        ))}
      </select>
      <p className="hint" id="style-hint">
        {style.description}
      </p>
      {usable.length < analysis.styles.length && (
        <details>
          <summary>Por que alguns estilos estão desligados</summary>
          <ul>
            {analysis.styles
              .filter((item) => item.unavailable_reason)
              .map((item) => (
                <li key={item.key}>
                  <strong>{item.label}:</strong> {item.unavailable_reason}
                </li>
              ))}
          </ul>
        </details>
      )}

      <label htmlFor="name">Como chamar o produto no vídeo</label>
      <input
        id="name"
        name="name"
        defaultValue={analysis.suggested_name}
        minLength={2}
        maxLength={60}
        aria-describedby="name-hint"
        required
      />
      <p className="hint" id="name-hint">
        Curto funciona melhor: a voz fala este nome no começo.
      </p>

      {style.needs === "situation" && (
        <>
          <label htmlFor="situation">Situação do dia a dia</label>
          <input
            id="situation"
            name="situation"
            maxLength={90}
            placeholder="o fio do fone sempre enrola na bolsa"
            aria-describedby="situation-hint"
            required
          />
          <p className="hint" id="situation-hint">
            Vira o gancho do vídeo. Escreva algo comum, sem dizer que aconteceu com você se não
            aconteceu.
          </p>
        </>
      )}
      {style.needs === "compare" && (
        <fieldset>
          <legend>Produto comparado</legend>
          {other ? (
            <>
              <p>
                {other.name}{" "}
                <button type="button" className="secondary" onClick={() => setOther(null)}>
                  Trocar
                </button>
              </p>
              <label htmlFor="compare_name">Como chamar este produto no vídeo</label>
              <input
                key={other.id}
                id="compare_name"
                name="compare_name"
                defaultValue={shortName(other.name)}
                minLength={2}
                maxLength={60}
                required
              />
            </>
          ) : (
            <ProductPicker label="Comparar com" exclude={[productId]} onPick={setOther} />
          )}
        </fieldset>
      )}
      {style.needs === "evidence" && (
        <fieldset>
          <legend>Registros verdadeiros</legend>
          <p className="hint">
            Os dois arquivos precisam ter comprovante guardado na biblioteca de mídia.
          </p>
          <EvidenceField label="Antes" media={before} onPick={setBefore} />
          <EvidenceField label="Depois" media={after} onPick={setAfter} />
          <label htmlFor="evidence_note">Quando, onde e como foi registrado</label>
          <textarea id="evidence_note" name="evidence_note" rows={3} maxLength={500} required />
          <label className="check">
            <input type="checkbox" name="evidence_confirmed" required />O antes e depois é
            verdadeiro, foi feito com este produto e posso comprovar.
          </label>
        </fieldset>
      )}
      <label className="check">
        <input type="checkbox" name="include_price" />
        Falar o preço do cadastro, quando o estilo não fala
      </label>

      <div className="columns">
        <div>
          <label htmlFor="target_seconds">Duração máxima</label>
          <select
            id="target_seconds"
            value={target}
            onChange={(event) => setTarget(Number(event.target.value))}
            aria-describedby="target-hint"
          >
            {analysis.durations.map((seconds) => (
              <option key={seconds} value={seconds}>
                {seconds} segundos
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="versions">Versões, cada uma com outro gancho</label>
          <select id="versions" name="versions" defaultValue="1">
            {[1, 2, 3].map((count) => (
              <option key={count}>{count}</option>
            ))}
          </select>
        </div>
      </div>
      <p className={isShort(estimate, target) ? "notice" : "hint"} id="target-hint">
        Com os dados deste produto, o vídeo deve ficar com cerca de {estimate} segundos.
        {isShort(estimate, target) &&
          " Para chegar mais perto do tempo escolhido, cadastre mais características no produto."}
      </p>
      <label htmlFor="template">Visual</label>
      <select id="template" name="template" defaultValue="">
        <option value="">Indicado para o estilo</option>
        {templates.map(({ key, label }) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
      <VoiceField
        status={analysis.voice}
        value={voice}
        speed={speed}
        onChange={setVoice}
        onSpeed={setSpeed}
      />
      {noMedia && (
        <label className="check notice">
          <input type="checkbox" required />
          Este produto não tem foto nem vídeo. Montar mesmo assim, só com texto sobre um fundo liso.
        </label>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <SubmitButton disabled={pending}>
        {pending ? "Montando…" : "Montar vídeo"}
      </SubmitButton>
    </form>
  );
}

function EvidenceField({
  label,
  media,
  onPick,
}: {
  label: string;
  media: Media | null;
  onPick: (media: Media) => void;
}) {
  const [picking, setPicking] = useState(false);
  return (
    <>
      <div className="scene-media">
        <span>
          <strong>{label}:</strong> {media?.title ?? "nenhum arquivo escolhido"}
        </span>
        <button
          type="button"
          className="secondary"
          onClick={() => setPicking(!picking)}
          aria-label={`Escolher arquivo de ${label.toLowerCase()}`}
        >
          Escolher
        </button>
      </div>
      {picking && (
        <MediaPicker
          kinds={["image", "video"]}
          onClose={() => setPicking(false)}
          onPick={(picked) => {
            onPick(picked);
            setPicking(false);
          }}
        />
      )}
    </>
  );
}

/** Até 60 caracteres, sem cortar palavra. */
function shortName(name: string): string {
  if (name.length <= 60) return name;
  const cut = name.slice(0, 61);
  return cut.slice(0, Math.max(cut.lastIndexOf(" "), 0) || 60);
}
