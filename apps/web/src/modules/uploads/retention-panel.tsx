"use client";

import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateOnly, formatDateTime, formatSize } from "@/lib/format";
import Link from "@/modules/shell/link";
import { videoPath } from "@/modules/videos/types";

import type { Retention } from "./types";

type Item = Retention["items"][number];

function situation(item: Item, enabled: boolean): string {
  if (item.reason) return `Fica guardado. ${item.reason}.`;
  if (item.keep) return "Fica guardado: você marcou Manter.";
  if (!enabled || !item.delete_on) return "Já publicado. Fica guardado com a limpeza desligada.";
  return `Será apagado a partir de ${formatDateTime(item.delete_on)}.`;
}

export function RetentionPanel({ initial }: { initial: Retention }) {
  const [retention, setRetention] = useState(initial);
  const [understood, setUnderstood] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { enabled, days, items, removed } = retention;

  async function send(path: string, body: object) {
    setPending(true);
    setError(null);
    const result = await apiSend<Retention>("PUT", path, body);
    setPending(false);
    if (!result.ok) return setError(result.message);
    setRetention(result.data);
    setUnderstood(false);
  }

  return (
    <>
      <section className="narrow" aria-labelledby="switch-title">
        <h2 id="switch-title">
          {enabled ? "A limpeza está ligada" : "A limpeza está desligada"}
        </h2>
        <p>
          Apaga do disco o vídeo já publicado, {days} dias depois da confirmação em todas as redes
          escolhidas: o MP4, o arquivo que você enviou e as prévias.
        </p>
        <p>
          Ficam sempre: textos, legendas, hashtags, histórico, produto, endereço da publicação e as
          suas fotos e clipes. Com falha, agendamento, resultado incerto ou rascunho no TikTok, o
          vídeo também fica.
        </p>
        {!enabled && (
          <>
            <p className="notice">
              O arquivo apagado não volta. Se o vídeo só existe aqui, baixe uma cópia ou marque
              Manter. Depois de ligar, nada é apagado nas primeiras 24 horas.
            </p>
            <label className="check">
              <input
                type="checkbox"
                checked={understood}
                onChange={(event) => setUnderstood(event.target.checked)}
              />
              Entendi o que será apagado e guardei cópia do que quero ter comigo.
            </label>
          </>
        )}
        <button
          type="button"
          className={enabled ? "secondary" : undefined}
          disabled={pending || (!enabled && !understood)}
          onClick={() => send("/video-retention", { enabled: !enabled, confirmed: understood })}
        >
          {enabled ? "Desligar limpeza" : "Ligar limpeza"}
        </button>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
      </section>

      <section className="block" aria-labelledby="items-title">
        <h2 id="items-title">Vídeos guardados com publicação</h2>
        {items.length === 0 && <p className="muted">Nenhum.</p>}
        <ul className="rows">
          {items.map((item) => (
            <li key={item.id}>
              <div>
                <Link href={videoPath(item.video)}>{item.video.title}</Link>
                <p>{situation(item, enabled)}</p>
                <p className="muted">
                  {item.product_name}, {formatSize(item.size_bytes)}
                  {item.published_at && `, publicado em ${formatDateOnly(item.published_at)}`}
                </p>
              </div>
              <div className="row-actions">
                <a href={`/api/v1/video-jobs/${item.id}/file?download=true`}>Baixar cópia</a>
                <button
                  type="button"
                  className="secondary"
                  aria-pressed={item.keep}
                  aria-label={`${item.keep ? "Não manter" : "Manter"}: ${item.video.title}`}
                  disabled={pending}
                  onClick={() => send(`/video-jobs/${item.id}/keep`, { keep: !item.keep })}
                >
                  {item.keep ? "Não manter mais" : "Manter"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      {removed.length > 0 && (
        <section className="block" aria-labelledby="removed-title">
          <h2 id="removed-title">Apagados pela limpeza</h2>
          <ul className="rows">
            {removed.map(({ id, video, removed_at }) => (
              <li key={id}>
                <div>
                  <Link href={videoPath(video)}>{video.title}</Link>
                  <p className="muted">{formatDateTime(removed_at)}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
