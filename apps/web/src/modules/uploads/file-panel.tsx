import { formatSeconds, formatSize } from "@/lib/format";
import { ActionButton } from "@/modules/shell/action-button";
import Link from "@/modules/shell/link";

import { type Upload, uploadStatus } from "./types";

/** O arquivo: conferência, falha, prévia para assistir. */
export function FilePanel({ upload }: { upload: Upload }) {
  const { result, status } = upload;
  return (
    <section aria-labelledby="file-title">
      <h2 id="file-title">1. Vídeo</h2>
      <p role="status">{uploadStatus(upload)}</p>
      {(status === "queued" || status === "processing") && (
        <>
          <progress max={100} value={upload.progress} aria-label="Preparo do vídeo" />
          <p className="hint">Você já pode escolher o produto. Esta tela se atualiza sozinha.</p>
        </>
      )}
      {status === "uploading" && (
        <p>
          <Link href="/publicar">Escolha o mesmo arquivo de novo</Link> para continuar de onde
          parou.
        </p>
      )}
      {status === "failed" && (
        <>
          <p className="form-error" role="alert">
            {upload.error_message}
          </p>
          {upload.error_detail && (
            <details>
              <summary>Detalhes técnicos</summary>
              <pre>{upload.error_detail}</pre>
            </details>
          )}
          <ActionButton method="POST" path={`/uploads/${upload.id}/retry`} label="Tentar de novo" />
        </>
      )}
      {upload.same_as && (
        <p className="notice">
          Este mesmo arquivo já foi enviado antes.{" "}
          <Link href={`/publicar/${upload.same_as}`}>Ver o primeiro envio</Link> para não publicar
          duas vezes.
        </p>
      )}
      {status === "ready" && !upload.file_available && (
        <p className="hint">O arquivo não está mais guardado. Os textos e o histórico continuam.</p>
      )}
      {upload.file_available && result && (
        <>
          <video
            className="portrait"
            src={`/api/v1/uploads/${upload.id}/file`}
            controls
            playsInline
            preload="metadata"
          />
          <p className="muted">
            {result.width} × {result.height}, {formatSeconds(result.duration_ms / 1000)},{" "}
            {formatSize(result.size_bytes)}
            {!result.has_sound && ", sem som"}.{" "}
            {upload.converted
              ? "Foi convertido para um formato que as redes aceitam."
              : "Já estava em um formato aceito: a qualidade é a do seu arquivo."}
          </p>
          {result.height < result.width && (
            <p className="hint">O vídeo está deitado. TikTok e Reels mostram melhor em pé.</p>
          )}
          {result.duration_ms > 600_000 && (
            <p className="hint">O TikTok aceita até 10 minutos. Este só serve para o Instagram.</p>
          )}
          <p>
            <a href={`/api/v1/uploads/${upload.id}/file?download=true`}>Baixar MP4</a>
          </p>
        </>
      )}
    </section>
  );
}
