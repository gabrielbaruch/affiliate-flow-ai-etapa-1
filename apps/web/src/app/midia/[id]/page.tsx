import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { formatDate, formatDateTime, formatSeconds, formatSize } from "@/lib/format";
import { requireAdmin } from "@/modules/auth/session";
import { MediaForm } from "@/modules/media/media-form";
import {
  KIND_LABELS,
  LICENSE_LABELS,
  type MediaDetail,
  ORIGIN_LABELS,
} from "@/modules/media/types";
import { ProofForm } from "@/modules/media/proof-form";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";

function Preview({ media }: { media: MediaDetail }) {
  const src = `/api/v1/media/${media.id}/file`;
  if (media.kind === "video")
    return <video className="preview" src={src} controls preload="metadata" />;
  if (media.kind === "audio")
    return <audio className="preview" src={src} controls preload="metadata" />;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- exige o cookie de sessão
    <img className="preview" src={src} alt={media.title} />
  );
}

export default async function MediaDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const media = await apiGet<MediaDetail>(`/media/${id}`);
  const facts = [
    ["Tipo", KIND_LABELS[media.kind]],
    ["Tamanho", formatSize(media.size_bytes)],
    ...(media.width ? [["Dimensões", `${media.width} × ${media.height} pixels`]] : []),
    ...(media.duration_ms !== null
      ? [["Duração", formatSeconds(media.duration_ms / 1000)]]
      : []),
    ["Origem", ORIGIN_LABELS[media.origin]],
    ["Licença", LICENSE_LABELS[media.license]],
    ...(media.license_expires_on ? [["Válida até", formatDate(media.license_expires_on)]] : []),
    ["Direito de uso confirmado em", formatDateTime(media.rights_confirmed_at)],
  ];

  return (
    <AppShell
      admin={admin}
      current="/midia"
      title={media.title}
      action={
        media.deleted_at ? (
          <ActionButton method="POST" path={`/media/${id}/restore`} label="Restaurar mídia" />
        ) : (
          <ActionButton
            method="DELETE"
            path={`/media/${id}`}
            label="Excluir mídia"
            confirm="Excluir esta mídia? Você poderá restaurá-la depois."
            redirectTo="/midia"
          />
        )
      }
    >
      {media.deleted_at && (
        <p className="notice">Mídia excluída em {formatDateTime(media.deleted_at)}.</p>
      )}
      {media.license_expired && (
        <p className="notice form-error">
          A licença venceu em {formatDate(media.license_expires_on ?? "")}. Não use este arquivo até
          renovar.
        </p>
      )}
      <div className="detail">
        <div>
          {!media.deleted_at && <Preview media={media} />}
          <dl className="facts">
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          {media.products.map((product) => (
            <p key={product.id}>
              <Link href={`/produtos/${product.id}`}>{product.name}</Link>
            </p>
          ))}
        </div>
        <div>
          {!media.deleted_at && <MediaForm media={media} />}
          <ProofForm media={media} />
        </div>
      </div>
    </AppShell>
  );
}
