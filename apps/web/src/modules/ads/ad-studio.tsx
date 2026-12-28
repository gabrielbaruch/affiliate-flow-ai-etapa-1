"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { Product } from "@/modules/products/types";

import { AdTextView } from "./ad-text";
import { Findings } from "./findings";
import { ProductFixes } from "./product-fixes";
import type { AdKind, AdText, Analysis } from "./types";

type Props = {
  product: Product;
  initialTexts: AdText[];
  /** Voz do sistema para a montagem; nula quando o serviço de voz está fora do ar. */
  voice: string | null;
};

type Loaded = { analysis: Analysis } | { error: string } | null;

export function AdStudio({ product: initialProduct, initialTexts, voice }: Props) {
  const router = useRouter();
  const [product, setProduct] = useState(initialProduct);
  const [loaded, setLoaded] = useState<Loaded>(null);
  const [texts, setTexts] = useState(initialTexts);
  const [seconds, setSeconds] = useState(90);
  const [busy, setBusy] = useState<AdKind | "montage" | null>(null);
  const [error, setError] = useState<{ step: AdKind | "montage"; text: string } | null>(null);

  const fetchAnalysis = useCallback(async (): Promise<Loaded> => {
    const result = await apiSend<Analysis>("GET", `/products/${initialProduct.id}/analysis`);
    return result.ok ? { analysis: result.data } : { error: result.message };
  }, [initialProduct.id]);

  useEffect(() => {
    let current = true;
    fetchAnalysis().then((next) => current && setLoaded(next));
    return () => {
      current = false;
    };
  }, [fetchAnalysis]);

  async function analyzeAgain() {
    setLoaded(null);
    setLoaded(await fetchAnalysis());
  }

  async function generate(kind: AdKind) {
    // A versão atual cresce a cada geração: usá-la como número traz sempre outro gancho.
    const variant = texts.find((text) => text.kind === kind)?.version ?? 0;
    setBusy(kind);
    setError(null);
    const result = await apiSend<AdText[]>("POST", `/products/${product.id}/ads`, {
      kind,
      variant,
    });
    setBusy(null);
    if (!result.ok) return setError({ step: kind, text: result.message });
    setTexts([...texts.filter((text) => text.kind !== kind), ...result.data]);
  }

  async function assemble(contentId: string) {
    setBusy("montage");
    setError(null);
    const result = await apiSend<{ video_id: string }>(
      "POST",
      `/products/${product.id}/ads/montage`,
      { content_id: contentId, voice },
    );
    if (!result.ok) {
      setBusy(null);
      return setError({ step: "montage", text: result.message });
    }
    // A prévia começa sozinha. Se não der, o botão dela está na próxima tela.
    await apiSend("POST", `/videos/${result.data.video_id}/jobs`, { kind: "preview" });
    router.push(`/videos/${result.data.video_id}`);
  }

  if (loaded === null) {
    return (
      <div role="status">
        <p>Analisando o produto…</p>
        <progress aria-label="Analisando o produto" />
      </div>
    );
  }
  if ("error" in loaded) {
    return (
      <div role="alert">
        <p className="form-error">A análise não terminou. {loaded.error}</p>
        <p>O produto está salvo. Nada precisa ser digitado de novo.</p>
        <button type="button" onClick={analyzeAgain}>
          Tentar de novo
        </button>
      </div>
    );
  }

  const { analysis } = loaded;
  const description = texts.find((text) => text.kind === "description");
  const commercials = texts
    .filter((text) => text.kind === "commercial")
    .sort((a, b) => (b.seconds ?? 0) - (a.seconds ?? 0));
  const commercial = commercials.find((text) => text.seconds === seconds) ?? commercials[0];
  const problem = (step: AdKind | "montage") =>
    error?.step === step && (
      <p className="form-error" role="alert">
        {error.text} Nada foi perdido: tente de novo.
      </p>
    );

  return (
    <>
      <div className="ad-actions">
        <button type="button" onClick={() => generate("commercial")} disabled={busy !== null}>
          {busy === "commercial"
            ? "Escrevendo o roteiro…"
            : commercial
              ? "Gerar outro roteiro de vídeo"
              : "Gerar vídeo"}
        </button>
        <button type="button" onClick={() => generate("description")} disabled={busy !== null}>
          {busy === "description"
            ? "Escrevendo a descrição…"
            : description
              ? "Gerar outra descrição"
              : "Gerar descrição"}
        </button>
      </div>
      {problem("commercial")}
      {problem("description")}

      {commercial && (
        <section className="block" aria-labelledby="commercial-title">
          <h2 id="commercial-title">Comercial em vídeo</h2>
          <p className="notice">
            O roteiro está pronto, mas o vídeo hiper-realista ainda não é gerado aqui: nenhum
            gerador de vídeo por IA está conectado. Copie o roteiro para usar em um gerador seu, ou
            faça uma montagem simples com as suas fotos.
          </p>
          <div className="chips copy" role="group" aria-label="Duração">
            {commercials.map((text) => (
              <button
                key={text.content_id}
                type="button"
                className={text === commercial ? undefined : "secondary"}
                aria-pressed={text === commercial}
                onClick={() => setSeconds(text.seconds ?? 90)}
              >
                {text.seconds} s
              </button>
            ))}
          </div>
          <AdTextView text={commercial} />
          <button
            type="button"
            onClick={() => assemble(commercial.content_id)}
            disabled={busy !== null || analysis.images === 0}
          >
            {busy === "montage"
              ? "Montando…"
              : `Fazer montagem de ${commercial.seconds} s com as fotos`}
          </button>
          {analysis.images === 0 && (
            <p className="hint">
              Para a montagem, envie ao menos uma foto em <em>Corrigir nome, características ou
              fotos</em>, mais abaixo.
            </p>
          )}
          {problem("montage")}
        </section>
      )}

      {description && (
        <section className="block" aria-labelledby="description-title">
          <h2 id="description-title">Descrição</h2>
          <AdTextView text={description} />
        </section>
      )}

      <section className="block" aria-labelledby="analysis-title">
        <h2 id="analysis-title">Análise do produto</h2>
        <div className="analysis">
          <div>
            <h3>Confirmado</h3>
            <p className="hint">Lido no link ou informado por você.</p>
            <Findings findings={analysis.confirmed} />
          </div>
          <div>
            <h3>Sugerido, confira</h3>
            <p className="hint">
              Ideias para este tipo de produto. Não vieram do anúncio.
            </p>
            <Findings findings={analysis.suggested} />
          </div>
        </div>
        {analysis.missing.length > 0 && (
          <div className="notice">
            <strong>Opcional, mas melhora muito o anúncio</strong>
            <ul>
              {analysis.missing.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}
        <ProductFixes
          product={product}
          hasPhotos={analysis.images > 0}
          onSaved={(saved) => {
            setProduct(saved);
            void fetchAnalysis().then(setLoaded);
          }}
        />
      </section>
    </>
  );
}
