"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatSize } from "@/lib/format";
import { SubmitButton } from "@/modules/shell/submit-button";

import { sendParts } from "./send-parts";
import { MAX_BYTES, PART_BYTES, type Upload } from "./types";

type State = { received: number; total: number } | null;

export function UploadForm() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [rights, setRights] = useState(false);
  const [sending, setSending] = useState<State>(null);
  const [stopped, setStopped] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const tooBig = file !== null && file.size > MAX_BYTES;

  useEffect(() => {
    if (!sending) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [sending]);

  function stop(message: string, resumable = false) {
    setSending(null);
    setStopped(resumable);
    setError(message);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    setError(null);
    setSending({ received: 0, total: file.size });
    // O servidor reconhece o mesmo arquivo e devolve o envio que ficou pela metade.
    const started = await apiSend<Upload>("POST", "/uploads", {
      filename: file.name,
      size_bytes: file.size,
      modified: file.lastModified,
      rights_confirmed: rights,
    });
    if (!started.ok) return stop(started.message);
    const path = `/uploads/${started.data.id}`;
    setSending({ received: started.data.received_bytes, total: file.size });
    const sent = await sendParts({
      total: file.size,
      from: started.data.received_bytes,
      partBytes: PART_BYTES,
      put: async (offset, end) => {
        const result = await apiSend<Upload>(
          "PUT",
          `${path}/parts?offset=${offset}`,
          file.slice(offset, end),
        );
        if (result.ok) return { ok: true, received: result.data.received_bytes };
        const refused = result.status !== undefined && result.status < 500 && result.status !== 429;
        return { ok: false, retry: !refused, message: result.message };
      },
      onProgress: (received) => setSending({ received, total: file.size }),
    });
    if (!sent.ok) return stop(sent.message, sent.resumable);
    const done = await apiSend("POST", `${path}/complete`);
    if (!done.ok) return stop(done.message, true);
    setSending(null);
    router.push(`/publicar/${started.data.id}`);
  }

  const percent = sending ? Math.floor((sending.received / sending.total) * 100) : 0;
  return (
    <form method="post" onSubmit={handleSubmit} className="narrow">
      <label htmlFor="video-file">Vídeo pronto</label>
      <input
        id="video-file"
        type="file"
        accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.m4v,.webm"
        disabled={sending !== null}
        aria-describedby="video-file-hint"
        onChange={(event) => {
          setFile(event.target.files?.[0] ?? null);
          setError(null);
          setStopped(false);
        }}
      />
      <p className="hint" id="video-file-hint">
        MP4, MOV ou WebM, de 3 segundos a 15 minutos, até 300 MB. O que as redes não aceitam é
        convertido aqui mesmo. Guarde uma cópia do original com você.
      </p>
      {tooBig && (
        <p className="form-error" role="alert">
          Este vídeo tem {formatSize(file.size)} e o máximo é 300 MB. Exporte em qualidade menor.
        </p>
      )}
      <label className="check">
        <input
          type="checkbox"
          checked={rights}
          disabled={sending !== null}
          onChange={(event) => setRights(event.target.checked)}
        />
        O vídeo é meu, ou tenho autorização para publicar a imagem, a voz e a música dele.
      </label>
      {sending && (
        <div role="status">
          <p>
            Enviando arquivo: {percent}% de {formatSize(sending.total)}. Não feche esta página.
          </p>
          <progress max={100} value={percent} aria-label="Envio do vídeo" />
        </div>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error} {stopped && "O que já chegou está guardado: continue de onde parou."}
        </p>
      )}
      <SubmitButton disabled={!file || tooBig || !rights || sending !== null}>
        {sending ? "Enviando…" : stopped ? "Continuar envio" : "Enviar vídeo"}
      </SubmitButton>
    </form>
  );
}
