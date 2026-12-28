"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { ProductPicker } from "@/modules/products/product-picker";
import { SubmitButton } from "@/modules/shell/submit-button";

import { LICENSE_LABELS, type MediaDetail, ORIGIN_LABELS, type ProductRef } from "./types";

const MAX_BYTES = 50 * 1024 * 1024;
const TEXT_FIELDS = [
  "title",
  "origin",
  "license",
  "source_url",
  "license_note",
  "attribution",
  "license_expires_on",
] as const;

type Props = { media?: MediaDetail; initialProducts?: ProductRef[] };

export function MediaForm({ media, initialProducts = [] }: Props) {
  const router = useRouter();
  const [products, setProducts] = useState(media?.products ?? initialProducts);
  const [license, setLicense] = useState<string>(media?.license ?? "");
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const file = form.get("file");
    if (file instanceof File && file.size > MAX_BYTES) {
      return setMessage({ text: "O arquivo passa de 50 MB.", failed: true });
    }
    setPending(true);
    setMessage(null);
    let result;
    if (media) {
      const values = Object.fromEntries(
        TEXT_FIELDS.map((name) => [name, String(form.get(name) ?? "").trim() || null]),
      );
      result = await apiSend<MediaDetail>("PUT", `/media/${media.id}`, {
        ...values,
        product_ids: products.map(({ id }) => id),
        rights_confirmed: form.has("rights_confirmed") || null,
      });
    } else {
      // Campos vazios são opcionais; a API espera que nem sejam enviados.
      for (const name of TEXT_FIELDS) if (!String(form.get(name)).trim()) form.delete(name);
      for (const { id } of products) form.append("product_ids", id);
      result = await apiSend<MediaDetail>("POST", "/media", form);
    }
    if (!result.ok) {
      setPending(false);
      return setMessage({ text: result.message, failed: true });
    }
    // No envio, o botão continua desligado até a próxima tela abrir: outro clique repetiria.
    if (!media) return router.push(`/midia/${result.data.id}`);
    setPending(false);
    setMessage({ text: "Alterações salvas.", failed: false });
    router.refresh();
  }

  return (
    <form method="post" onSubmit={handleSubmit}>
      {!media && (
        <>
          <label htmlFor="file">Arquivo</label>
          <input
            id="file"
            name="file"
            type="file"
            accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif,video/mp4,video/webm,video/quicktime,audio/mpeg,audio/wav,audio/mp4,.m4a,.mov"
            aria-describedby="file-hint"
            required
          />
          <p className="hint" id="file-hint">
            Foto JPEG, PNG, WebP ou HEIC (iPhone), vídeo MP4, MOV ou WebM e áudio MP3, WAV ou M4A,
            até 50 MB. Fotos muito grandes são reduzidas. Vídeos e áudios mantêm os metadados do arquivo, que podem incluir a localização.
          </p>
        </>
      )}
      <label htmlFor="title">Título</label>
      <input
        id="title"
        name="title"
        defaultValue={media?.title}
        minLength={2}
        maxLength={200}
        required
      />
      <div className="columns">
        <div>
          <label htmlFor="origin">Origem</label>
          <select id="origin" name="origin" defaultValue={media?.origin ?? ""} required>
            <option value="" disabled>
              Escolha
            </option>
            {Object.entries(ORIGIN_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="license">Licença</label>
          <select
            id="license"
            name="license"
            value={license}
            onChange={(event) => setLicense(event.target.value)}
            required
          >
            <option value="" disabled>
              Escolha
            </option>
            {Object.entries(LICENSE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <label htmlFor="attribution">
        Crédito ao autor {license === "cc_by" ? "(exigido pela CC BY)" : "(opcional)"}
      </label>
      <input
        id="attribution"
        name="attribution"
        defaultValue={media?.attribution ?? ""}
        maxLength={300}
        required={license === "cc_by"}
      />
      <label htmlFor="source_url">Endereço da fonte (opcional)</label>
      <input
        id="source_url"
        name="source_url"
        type="url"
        defaultValue={media?.source_url ?? ""}
        maxLength={2048}
        placeholder="https://"
      />
      <div className="columns">
        <div>
          <label htmlFor="license_note">Detalhes da licença (opcional)</label>
          <input
            id="license_note"
            name="license_note"
            defaultValue={media?.license_note ?? ""}
            maxLength={300}
          />
        </div>
        <div>
          <label htmlFor="license_expires_on">Válida até (opcional)</label>
          <input
            id="license_expires_on"
            name="license_expires_on"
            type="date"
            defaultValue={media?.license_expires_on ?? ""}
          />
        </div>
      </div>

      <fieldset>
        <legend>Produtos associados</legend>
        {products.length === 0 && <p className="muted">Nenhum produto associado.</p>}
        <ul className="rows">
          {products.map((product) => (
            <li key={product.id}>
              <span>{product.name}</span>
              <button
                type="button"
                className="secondary"
                onClick={() => setProducts(products.filter(({ id }) => id !== product.id))}
              >
                Remover
              </button>
            </li>
          ))}
        </ul>
        <ProductPicker
          label="Associar outro produto"
          exclude={products.map(({ id }) => id)}
          onPick={(product) => setProducts([...products, product])}
        />
      </fieldset>

      <label className="check">
        <input type="checkbox" name="rights_confirmed" value="true" required={!media} />
        {media
          ? "Confirmo o direito de uso (necessário ao mudar origem, licença, crédito, fonte ou validade)."
          : "Tenho o direito de usar este arquivo para divulgação comercial."}
      </label>
      {message && (
        <p
          className={message.failed ? "form-error" : "ok"}
          role={message.failed ? "alert" : "status"}
        >
          {message.text}
        </p>
      )}
      <SubmitButton disabled={pending}>
        {pending ? "Salvando…" : media ? "Salvar alterações" : "Enviar mídia"}
      </SubmitButton>
    </form>
  );
}
