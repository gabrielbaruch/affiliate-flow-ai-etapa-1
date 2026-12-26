import { formatDateTime, formatSeconds } from "@/lib/format";
import type { AffiliateLink } from "@/modules/products/types";
import type { VideoJob } from "@/modules/videos/types";

const describeJob = (job: VideoJob) =>
  `${job.video.title}, versão ${job.revision}, ${formatSeconds((job.duration_ms ?? 0) / 1000)}, ${formatDateTime(job.created_at)}`;

type VideoProps = {
  jobs: VideoJob[];
  /** Vídeo já escolhido, que pode não ter mais arquivo. */
  current?: VideoJob | null;
  value: string;
  onChange: (id: string) => void;
};

export function VideoSelect({ jobs, current, value, onChange }: VideoProps) {
  const lost = current && !jobs.some(({ id }) => id === current.id) ? current : null;
  return (
    <>
      <label htmlFor="video_job_id">Vídeo (MP4 final)</label>
      <select id="video_job_id" value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">Escolher depois</option>
        {lost && <option value={lost.id}>{describeJob(lost)} (indisponível)</option>}
        {jobs.map((job) => (
          <option key={job.id} value={job.id}>
            {describeJob(job)}
          </option>
        ))}
      </select>
    </>
  );
}

type LinkProps = {
  links: AffiliateLink[];
  current?: AffiliateLink | null;
  value: string;
  onChange: (id: string) => void;
};

export function LinkSelect({ links, current, value, onChange }: LinkProps) {
  const lost = current && !links.some(({ id }) => id === current.id) ? current : null;
  return (
    <>
      <label htmlFor="link_id">Link de afiliado</label>
      <select id="link_id" value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">Escolher depois</option>
        {lost && <option value={lost.id}>{lost.url} (excluído)</option>}
        {links.map((link) => (
          <option key={link.id} value={link.id}>
            {link.label ? `${link.label}: ${link.url}` : link.url}
          </option>
        ))}
      </select>
    </>
  );
}
