import type { Network, PostStatus } from "@/modules/posts/types";
import { POST_STATUS } from "@/modules/posts/types";
import type { Platform } from "@/modules/products/types";
import type { VideoOrigin } from "@/modules/videos/types";
import { PUBLICATION_STATUS, type PublicationStatus } from "@/modules/publishing/types";

export type UploadPost = {
  id: string;
  network: Network;
  status: PostStatus;
  publication: {
    id: string;
    status: PublicationStatus;
    scheduled: boolean;
    due_at: string;
    source: "platform" | "admin" | null;
    message: string | null;
    permalink: string | null;
  } | null;
};

export type Upload = {
  id: string;
  title: string;
  filename: string;
  size_bytes: number;
  received_bytes: number;
  status: "uploading" | "queued" | "processing" | "ready" | "failed";
  progress: number;
  error_message: string | null;
  error_detail: string | null;
  converted: boolean | null;
  result: {
    size_bytes: number;
    width: number;
    height: number;
    duration_ms: number;
    has_sound: boolean;
  } | null;
  about: string;
  caption: string;
  hashtags: string[];
  product: { id: string; name: string; platform: Platform } | null;
  created_at: string;
  deleted_at: string | null;
  file_available: boolean;
  same_as: string | null;
  posts: UploadPost[];
};

export type Retention = {
  enabled: boolean;
  enabled_at: string | null;
  days: number;
  items: {
    id: string;
    video: RetentionVideo;
    product_name: string;
    size_bytes: number;
    published_at: string | null;
    reason: string | null;
    keep: boolean;
    delete_on: string | null;
  }[];
  removed: { id: string; video: RetentionVideo; removed_at: string }[];
};
type RetentionVideo = { id: string; title: string; origin: VideoOrigin };

export const MAX_BYTES = 300 * 1024 * 1024;
/** Mesmo limite da API para cada parte. */
export const PART_BYTES = 8 * 1024 * 1024;

const percent = (upload: Upload) =>
  Math.floor((upload.received_bytes / upload.size_bytes) * 100);

/** Situação do arquivo, antes de existir publicação. */
export function uploadStatus(upload: Upload): string {
  switch (upload.status) {
    case "uploading":
      return `Envio parado em ${percent(upload)}%`;
    case "queued":
      return "Na fila para conferir";
    case "processing":
      return `Conferindo e preparando: ${upload.progress}%`;
    case "failed":
      return "Não foi possível preparar";
    case "ready":
      if (!upload.file_available) return "Arquivo apagado";
      return upload.product ? "Pronto" : "Aguardando produto";
  }
}

/** Situação em uma rede: do rascunho ao resultado. */
export function postStatus({ status, publication }: UploadPost): string {
  if (!publication || publication.status === "canceled") return POST_STATUS[status];
  if (publication.status === "waiting" && publication.scheduled) return "Agendada";
  if (publication.status === "published") {
    return publication.source === "platform"
      ? "Publicada, confirmada pela rede"
      : "Publicada, informada por você";
  }
  return PUBLICATION_STATUS[publication.status];
}

/** Situações que mudam sozinhas: a tela se atualiza. */
export function isMoving(upload: Upload): boolean {
  return (
    upload.status === "queued" ||
    upload.status === "processing" ||
    upload.posts.some(
      ({ publication }) =>
        publication &&
        (["sending", "processing", "publishing"].includes(publication.status) ||
          (publication.status === "waiting" && !publication.scheduled)),
    )
  );
}
