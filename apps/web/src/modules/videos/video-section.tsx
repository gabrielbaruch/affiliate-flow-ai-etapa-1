import Link from "@/modules/shell/link";

import { formatDateTime } from "@/lib/format";
import type { Page } from "@/modules/products/types";

import { type VideoListItem, videoPath } from "./types";

export function VideoSection({
  productId,
  videos,
}: {
  productId: string;
  videos: Page<VideoListItem>;
}) {
  return (
    <section aria-labelledby="videos-title">
      <h2 id="videos-title">Vídeos</h2>
      {videos.total === 0 && <p className="muted">Nenhum vídeo criado.</p>}
      <ul className="rows">
        {videos.items.map((video) => (
          <li key={video.id}>
            <div>
              <Link href={videoPath(video)}>{video.title}</Link>
              {video.version_label && ` (${video.version_label})`}
              <p className="muted">
                Versão {video.revision}, {formatDateTime(video.updated_at)}
              </p>
            </div>
          </li>
        ))}
      </ul>
      {videos.total > videos.items.length && (
        <p>
          <Link href={`/videos?product_id=${productId}`}>Ver todos os vídeos</Link>
        </p>
      )}
      <Link href={`/videos/estudio?product_id=${productId}`}>Criar no estúdio</Link>{" "}
      <Link href={`/videos/novo?product_id=${productId}`}>Montar vídeo simples</Link>
    </section>
  );
}
