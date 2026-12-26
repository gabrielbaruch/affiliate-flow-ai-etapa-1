"use client";

import Link from "@/modules/shell/link";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";

import { JobItem } from "./job-item";
import { isActive, type Video, type VideoJob } from "./types";
import { useJobs } from "./use-jobs";

type Props = { video: Video; initialJobs: VideoJob[]; unsaved: boolean };

export function RenderPanel({ video, initialJobs, unsaved }: Props) {
  const { jobs, reload } = useJobs(`video_id=${video.id}&page_size=10`, initialJobs);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const watchable =
    jobs.find((job) => job.kind === "preview" && job.file_available) ??
    jobs.find((job) => job.file_available);
  const blocked = pending || unsaved || video.problems.length > 0;
  const running = (kind: VideoJob["kind"]) => jobs.some((job) => job.kind === kind && isActive(job));

  async function generate(kind: VideoJob["kind"]) {
    setPending(true);
    setError(null);
    const result = await apiSend<VideoJob>("POST", `/videos/${video.id}/jobs`, { kind });
    setPending(false);
    if (!result.ok) setError(result.message);
    await reload();
  }

  return (
    <section aria-labelledby="render-title">
      <h2 id="render-title">Gerar vídeo</h2>
      {watchable && (
        <>
          <video
            key={watchable.id}
            className="portrait"
            src={`/api/v1/video-jobs/${watchable.id}/file`}
            controls
            playsInline
            preload="metadata"
          />
          {(unsaved || watchable.revision !== video.revision) && (
            <p className="hint">
              Este arquivo é da versão {watchable.revision} e não mostra as últimas mudanças.
            </p>
          )}
        </>
      )}
      {video.problems.length > 0 && (
        <div className="notice">
          <strong>Resolva antes de gerar</strong>
          <ul>
            {video.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      {unsaved && <p className="muted">Salve o vídeo para gerar com as mudanças.</p>}
      <div className="row-actions copy">
        <button
          type="button"
          onClick={() => generate("preview")}
          disabled={blocked || running("preview")}
        >
          Gerar prévia
        </button>
        <button
          type="button"
          onClick={() => generate("export")}
          disabled={blocked || running("export")}
        >
          Exportar MP4
        </button>
      </div>
      <p className="hint">
        A prévia sai rápido, em 540 × 960. O MP4 final tem{" "}
        {video.spec.resolution === 720 ? "720 × 1280" : "1080 × 1920"} e 30 quadros por segundo.
      </p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {jobs.length > 0 && <h3>Tarefas</h3>}
      <ol className="history" aria-live="polite">
        {jobs.map((job) => (
          <JobItem key={job.id} job={job} onChange={reload} />
        ))}
      </ol>
      {jobs.some((job) => job.status === "queued") && (
        <p className="hint">
          Se ficar muito tempo na fila, veja se o worker está no ar em{" "}
          <Link href="/dashboard">Serviços</Link>.
        </p>
      )}
    </section>
  );
}
