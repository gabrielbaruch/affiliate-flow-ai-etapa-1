"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { SubmitButton } from "@/modules/shell/submit-button";

import { PhotoFields } from "./photo-fields";
import { type Right, sendPhotos } from "./photos";
import { type AdStarted, looksLikeAffiliate } from "./types";

/** Só o link é obrigatório. O nome aparece quando o endereço não o traz. */
export function StartForm() {
  const router = useRouter();
  const [link, setLink] = useState("");
  const [affiliate, setAffiliate] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [right, setRight] = useState<Right | "">("");
  const [needsName, setNeedsName] = useState(false);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  // O produto já salvo quando alguma foto falha: tentar de novo não cadastra outra vez.
  const [saved, setSaved] = useState<AdStarted | null>(null);
  const needsConfirmation = affiliate.trim() !== "" || looksLikeAffiliate(link);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    setError("");
    setProgress("Identificando o produto…");
    let product = saved;
    if (!product) {
      const result = await apiSend<AdStarted>("POST", "/ads/start", {
        link: link.trim(),
        note: text("note"),
        affiliate_url: affiliate.trim() || null,
        official_confirmed: form.has("official_confirmed"),
        name: text("name") || null,
      });
      if (!result.ok) {
        if (result.fields?.includes("name")) setNeedsName(true);
        setProgress("");
        return setError(result.message);
      }
      product = result.data;
      setSaved(product);
    }
    if (files.length > 0 && right) {
      const { failed, reason } = await sendPhotos(product.product_id, files, right, setProgress);
      if (failed.length > 0) {
        setFiles(failed);
        setProgress("");
        return setError(reason);
      }
    }
    setProgress("Analisando o produto…");
    router.push(`/produtos/${product.product_id}/anuncio${product.created ? "" : "?existente=1"}`);
  }

  return (
    <form method="post" onSubmit={handleSubmit} aria-busy={progress !== ""}>
      <label htmlFor="link">Link do produto</label>
      <input
        id="link"
        name="link"
        className="main-field"
        inputMode="url"
        value={link}
        onChange={(event) => {
          setLink(event.target.value);
          setSaved(null);
        }}
        maxLength={4000}
        placeholder="Cole aqui o link da Shopee ou do Mercado Livre"
        autoComplete="off"
        autoFocus
        required
      />
      {needsName && (
        <>
          <label htmlFor="name">Nome do produto</label>
          <input id="name" name="name" minLength={2} maxLength={200} autoFocus required />
        </>
      )}
      <PhotoFields files={files} right={right} onFiles={setFiles} onRight={setRight} />
      <details>
        <summary>Observação e link de afiliado (opcional)</summary>
        <label htmlFor="note">Observação ou texto do anúncio</label>
        <textarea
          id="note"
          name="note"
          rows={4}
          maxLength={5000}
          aria-describedby="note-hint"
        />
        <p className="hint" id="note-hint">
          Se colar a lista de características do anúncio, ela entra no roteiro.
        </p>
        <label htmlFor="affiliate_url">Link de afiliado</label>
        <input
          id="affiliate_url"
          name="affiliate_url"
          inputMode="url"
          value={affiliate}
          onChange={(event) => setAffiliate(event.target.value)}
          maxLength={4000}
          autoComplete="off"
        />
      </details>
      {needsConfirmation && (
        <label className="check">
          <input type="checkbox" name="official_confirmed" required />
          Gerei este link de afiliado no programa oficial da loja
        </label>
      )}
      {error && (
        <div className="form-error" role="alert">
          <p>{error}</p>
          {saved && (
            <p>
              O produto já está salvo. Tente de novo para enviar só o que faltou, ou{" "}
              <a href={`/produtos/${saved.product_id}/anuncio`}>continue sem estes arquivos</a>.
            </p>
          )}
        </div>
      )}
      <SubmitButton className="main-button" disabled={progress !== ""}>
        {progress || (saved ? "Tentar de novo" : "Analisar produto")}
      </SubmitButton>
    </form>
  );
}
