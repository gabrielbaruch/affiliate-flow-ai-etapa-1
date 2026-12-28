"use client";

import Link from "@/modules/shell/link";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateOnly, formatPrice } from "@/lib/format";
import { SubmitButton } from "@/modules/shell/submit-button";

import { ClaimsCheck } from "./claims-check";
import type { Landing, LandingItem } from "./types";

type Props = {
  item: LandingItem;
  first: boolean;
  last: boolean;
  busy: boolean;
  onSaved: (landing: Landing) => void;
  onMove: (step: -1 | 1) => void;
  onRemove: () => void;
};

export function ItemCard({ item, first, last, busy, onSaved, onMove, onRemove }: Props) {
  const { product } = item;
  const images = product.media.filter((media) => media.kind === "image" && !media.license_expired);
  const known = (id: string | null, list: { id: string }[]) =>
    list.some((entry) => entry.id === id) ? (id ?? "") : "";
  const [linkId, setLinkId] = useState(known(item.link_id, product.links));
  const [mediaId, setMediaId] = useState(known(item.media_id, images));
  const [description, setDescription] = useState(item.description);
  const [showPrice, setShowPrice] = useState(item.show_price);
  const [visible, setVisible] = useState(item.visible);
  const [confirmed, setConfirmed] = useState(false);
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setMessage(null);
    const result = await apiSend<Landing>("PUT", `/landing/items/${item.id}`, {
      link_id: linkId || null,
      media_id: mediaId || null,
      description,
      show_price: showPrice,
      visible,
      claims_confirmed: confirmed,
    });
    setPending(false);
    if (!result.ok) {
      setNeedsConfirmation(result.message.includes("alertas"));
      return setMessage({ text: result.message, failed: true });
    }
    setNeedsConfirmation(false);
    setConfirmed(false);
    setMessage({ text: "Produto salvo.", failed: false });
    onSaved(result.data);
  }

  return (
    <li className="scene">
      <div className="scene-head">
        <h3>
          <Link href={`/produtos/${product.id}`}>{product.name}</Link>
        </h3>
        <button
          type="button"
          className="secondary"
          disabled={first || busy}
          onClick={() => onMove(-1)}
        >
          Subir
        </button>
        <button
          type="button"
          className="secondary"
          disabled={last || busy}
          onClick={() => onMove(1)}
        >
          Descer
        </button>
        <button type="button" className="secondary" disabled={busy} onClick={onRemove}>
          Tirar
        </button>
      </div>
      {item.problems.length > 0 && (
        <p className="notice">Não aparece na página. {item.problems.join(" ")}</p>
      )}
      {item.warnings.map((warning) => (
        <p key={warning} className="hint">
          {warning}
        </p>
      ))}
      <form method="post" onSubmit={handleSubmit}>
        <label htmlFor={`link-${item.id}`}>Link de afiliado</label>
        <select
          id={`link-${item.id}`}
          value={linkId}
          onChange={(event) => setLinkId(event.target.value)}
        >
          <option value="">
            {product.links.length ? "Escolha um link" : "Nenhum link cadastrado"}
          </option>
          {product.links.map((link) => (
            <option key={link.id} value={link.id}>
              {link.label ? `${link.label}: ${link.url}` : link.url}
            </option>
          ))}
        </select>
        <label htmlFor={`image-${item.id}`}>Imagem</label>
        <select
          id={`image-${item.id}`}
          value={mediaId}
          onChange={(event) => setMediaId(event.target.value)}
        >
          <option value="">Sem imagem</option>
          {images.map((media) => (
            <option key={media.id} value={media.id}>
              {media.title}
            </option>
          ))}
        </select>
        <label htmlFor={`description-${item.id}`}>Descrição, opcional</label>
        <textarea
          id={`description-${item.id}`}
          rows={2}
          value={description}
          onChange={(event) => {
            setDescription(event.target.value);
            setConfirmed(false);
          }}
          maxLength={400}
        />
        <label className="check">
          <input
            type="checkbox"
            checked={showPrice}
            disabled={product.price === null && !showPrice}
            onChange={(event) => setShowPrice(event.target.checked)}
          />
          {product.price === null
            ? "Mostrar o preço: ainda não informado"
            : `Mostrar o preço, ${formatPrice(product.price)}, conferido em ${formatDateOnly(product.values_checked_at)}`}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={visible}
            onChange={(event) => setVisible(event.target.checked)}
          />
          Visível na página
        </label>
        {needsConfirmation && <ClaimsCheck checked={confirmed} onChange={setConfirmed} />}
        {message && (
          <p
            className={message.failed ? "form-error" : "ok"}
            role={message.failed ? "alert" : "status"}
          >
            {message.text}
          </p>
        )}
        <SubmitButton disabled={pending}>
          {pending ? "Salvando…" : "Salvar produto"}
        </SubmitButton>
      </form>
    </li>
  );
}
