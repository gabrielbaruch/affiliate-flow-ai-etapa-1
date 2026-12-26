"use client";

import { useEffect, useId, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatSeconds } from "@/lib/format";
import type { Page } from "@/modules/products/types";

import { hasThumbnail, KIND_LABELS, type Media } from "./types";

type Kind = Media["kind"];
type Props = { kinds: [Kind, ...Kind[]]; onPick: (media: Media) => void; onClose: () => void };

/** Escolhe um arquivo da biblioteca. Não aceita endereço externo. */
export function MediaPicker({ kinds, onPick, onClose }: Props) {
  const id = useId();
  const [kind, setKind] = useState<Kind>(kinds[0]);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Media[] | null>(null);

  useEffect(() => {
    let current = true;
    const timer = setTimeout(async () => {
      const search = new URLSearchParams({ q: query, kind, page_size: "12" });
      const result = await apiSend<Page<Media>>("GET", `/media?${search}`);
      if (current) setFound(result.ok ? result.data.items : []);
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query, kind]);

  return (
    <div className="media-picker">
      <div className="columns">
        {kinds.length > 1 && (
          <div>
            <label htmlFor={`${id}-kind`}>Tipo</label>
            <select
              id={`${id}-kind`}
              value={kind}
              onChange={(event) => setKind(event.target.value as Kind)}
            >
              {kinds.map((value) => (
                <option key={value} value={value}>
                  {KIND_LABELS[value]}
                </option>
              ))}
            </select>
          </div>
        )}
        <div>
          <label htmlFor={id}>Pesquisar na biblioteca</label>
          <input
            id={id}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
            maxLength={200}
          />
        </div>
      </div>
      {found?.length === 0 && (
        <p className="muted">
          Nada encontrado.{" "}
          <a href="/midia/nova" target="_blank">
            Enviar mídia em outra aba
          </a>
        </p>
      )}
      <ul className="picker-grid">
        {found?.map((media) => (
          <li key={media.id}>
            <button
              type="button"
              className="secondary"
              onClick={() => onPick(media)}
              disabled={media.license_expired}
            >
              {hasThumbnail(media) && (
                // eslint-disable-next-line @next/next/no-img-element -- exige o cookie de sessão
                <img src={`/api/v1/media/${media.id}/file?size=thumb`} alt="" loading="lazy" />
              )}
              <span>{media.title}</span>
              {media.duration_ms !== null && (
                <span className="hint">{formatSeconds(media.duration_ms / 1000)}</span>
              )}
              {media.license_expired && <span className="form-error">Licença vencida</span>}
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className="secondary" onClick={onClose}>
        Fechar
      </button>
    </div>
  );
}
