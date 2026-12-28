import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { toInput } from "@/lib/format";
import { requireAdmin } from "@/modules/auth/session";
import type { Page } from "@/modules/products/types";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";
import { isShort } from "@/modules/studio/duration";
import { Versions } from "@/modules/studio/versions";
import type { VoiceStatus } from "@/modules/studio/types";
import {
  totalSeconds,
  type Video,
  type VideoJob,
  type VideoTemplate,
} from "@/modules/videos/types";
import { VideoEditor } from "@/modules/videos/video-editor";

export default async function VideoPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const [video, templates, jobs, voices] = await Promise.all([
    apiGet<Video>(`/videos/${id}`),
    apiGet<VideoTemplate[]>("/video-templates"),
    apiGet<Page<VideoJob>>(`/video-jobs?video_id=${id}&page_size=10`),
    apiGet<VoiceStatus>("/voices"),
  ]);

  return (
    <AppShell
      admin={admin}
      current="/videos"
      title={video.title}
      action={
        video.deleted_at ? (
          <ActionButton method="POST" path={`/videos/${id}/restore`} label="Restaurar vídeo" />
        ) : (
          <ActionButton
            method="DELETE"
            path={`/videos/${id}`}
            label="Excluir vídeo"
            confirm="Excluir este vídeo? Você poderá restaurá-lo depois."
            redirectTo="/videos"
          />
        )
      }
    >
      <p>
        Produto: <Link href={`/produtos/${video.product.id}`}>{video.product.name}</Link>. Versão{" "}
        {video.revision}.
        {video.content_id && (
          <>
            {" "}
            <Link href={`/conteudos/${video.content_id}`}>Ver conteúdo de origem</Link>
          </>
        )}{" "}
        <Link href={`/publicacoes/novo?product_id=${video.product.id}`}>
          Preparar publicação para TikTok e Instagram
        </Link>
      </p>
      {video.deleted_at ? (
        <p className="notice">Vídeo excluído. Restaure para editar ou gerar.</p>
      ) : (
        <>
          {video.target_seconds !== null &&
            isShort(totalSeconds(video.spec.scenes), video.target_seconds) && (
              <p className="notice">
                Você pediu até {video.target_seconds} segundos e o vídeo ficou com{" "}
                {toInput(String(totalSeconds(video.spec.scenes)))}: os dados do produto não rendem
                mais cenas. Acrescente cenas abaixo ou{" "}
                <Link href={`/produtos/${video.product.id}`}>cadastre mais características</Link> e
                monte de novo.
              </p>
            )}
          <Versions video={video} />
          <VideoEditor
            key={video.id}
            video={video}
            templates={templates}
            jobs={jobs.items}
            voices={voices}
          />
        </>
      )}
    </AppShell>
  );
}
