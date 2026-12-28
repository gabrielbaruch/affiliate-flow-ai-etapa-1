"use client";

import Link from "@/modules/shell/link";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateTime, formatSeconds, formatSize } from "@/lib/format";

import { isActive, JOB_KIND, JOB_STATUS, type VideoJob, videoPath } from "./types";

type Props = { job: VideoJob; onChange: () => void; showVideo?: boolean };

export function JobItem({ job, onChange, showVideo = false }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const path = `/video-jobs/${job.id}`;
  const credits = job.media.flatMap(({ attribution }) => attribution ?? []);

  async function act(method: "POST" | "DELETE", target: string, question?: string) {
    if (question && !window.confirm(question)) return;
    setPending(true);
    setError(null);
    const result = await apiSend(method, target);
    setPending(false);
    if (!result.ok) setError(result.message);
    onChange();
  }

  return (
    <li>
      <div className="factor-head">
        <strong>
          {JOB_KIND[job.kind]}, versão {job.revision}
        </strong>
        <time dateTime={job.created_at}>{formatDateTime(job.created_at)}</time>
      </div>
      {showVideo && <Link href={videoPath(job.video)}>{job.video.title}</Link>}
      <p className={job.status === "failed" ? "form-error" : "muted"}>
        {JOB_STATUS[job.status]}
        {job.status === "running" && `: ${job.progress}%`}
        {job.status === "succeeded" &&
          `: ${job.width} × ${job.height}, ${formatSeconds((job.duration_ms ?? 0) / 1000)}, ${formatSize(job.size_bytes ?? 0)}${job.has_sound ? "" : ", sem som"}`}
        {job.error_message && `: ${job.error_message}`}
      </p>
      {isActive(job) && (
        <progress
          max={100}
          value={job.progress}
          aria-label={`Andamento: ${JOB_KIND[job.kind]}`}
        />
      )}
      {job.error_detail && (
        <details>
          <summary>Detalhes técnicos</summary>
          <pre>{job.error_detail}</pre>
        </details>
      )}
      {credits.length > 0 && job.status === "succeeded" && (
        <p className="hint">Inclua na publicação os créditos: {[...new Set(credits)].join("; ")}</p>
      )}
      {job.status === "succeeded" && !job.file_available && (
        <p className="hint">
          {job.removal_reason === "retention"
            ? "Apagado pela limpeza automática, depois da publicação."
            : "O arquivo não está mais guardado."}
        </p>
      )}
      <div className="row-actions">
        {isActive(job) && (
          <button
            type="button"
            className="secondary"
            disabled={pending}
            onClick={() => act("POST", `${path}/cancel`)}
          >
            Cancelar
          </button>
        )}
        {job.file_available && (
          <>
            <a href={`/api/v1${path}/file?download=true`}>
              Baixar {job.kind === "export" ? "MP4" : "prévia"}
            </a>
            {job.video.origin === "studio" && (
              <a href={`/api/v1${path}/subtitles`}>Baixar legendas (SRT)</a>
            )}
            <button
              type="button"
              className="secondary"
              disabled={pending}
              onClick={() =>
                act("DELETE", `${path}/file`, "Apagar este arquivo do disco? Não há como desfazer.")
              }
            >
              Apagar arquivo
            </button>
          </>
        )}
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </li>
  );
}
