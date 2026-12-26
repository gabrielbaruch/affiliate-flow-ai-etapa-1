import Link from "@/modules/shell/link";

import { formatSeconds } from "@/lib/format";

import { hasThumbnail, KIND_LABELS, LICENSE_LABELS, type Media } from "./types";

export function MediaGrid({ items }: { items: Media[] }) {
  return (
    <ul className="images">
      {items.map((media) => (
        <li key={media.id}>
          <Link href={`/midia/${media.id}`}>
            {hasThumbnail(media) ? (
              // eslint-disable-next-line @next/next/no-img-element -- exige o cookie de sessão
              <img src={`/api/v1/media/${media.id}/file?size=thumb`} alt="" loading="lazy" />
            ) : (
              <span className="media-placeholder">{KIND_LABELS[media.kind]}</span>
            )}
            {media.title}
          </Link>
          <p className="hint">
            {media.kind !== "image" && `${KIND_LABELS[media.kind]}, `}
            {media.duration_ms !== null && `${formatSeconds(media.duration_ms / 1000)}, `}
            {LICENSE_LABELS[media.license]}
          </p>
          {media.license_expired && <p className="form-error">Licença vencida</p>}
        </li>
      ))}
    </ul>
  );
}
