import type { Issue } from "@/modules/content/types";
import type { Media } from "@/modules/media/types";
import type { Platform } from "@/modules/products/types";

export const MOVES = {
  zoom_in: "Aproximar",
  zoom_out: "Afastar",
  pan_left: "Para a esquerda",
  pan_right: "Para a direita",
  pan_up: "Para cima",
  detail: "Ir ao detalhe",
} as const;
export const TRANSITIONS = {
  cut: "Corte seco",
  fade: "Fusão",
  slide_left: "Deslizar para o lado",
  slide_up: "Deslizar para cima",
  zoom: "Zoom",
  circle: "Círculo",
} as const;

export type Scene = {
  media_id: string | null;
  seconds: number;
  text: string;
  caption: string;
  fit: "cover" | "contain";
  motion: boolean;
  clip_start: number;
  clip_volume: number;
  move: keyof typeof MOVES;
  transition: keyof typeof TRANSITIONS;
};

export type VideoSpec = {
  template: string;
  disclosure: boolean;
  scenes: Scene[];
  narration_id: string | null;
  narration_volume: number;
  soundtrack_id: string | null;
  soundtrack_volume: number;
  voice: string | null;
  voice_speed: number;
  caption_style: "block" | "words";
  pace: "calm" | "dynamic";
  effects: boolean;
  simulation: boolean;
  resolution: 1080 | 720;
};

export type VideoTemplate = { key: string; label: string; description: string };

export type VideoOrigin = "studio" | "upload";
export const videoPath = ({ id, origin }: { id: string; origin: VideoOrigin }) =>
  origin === "upload" ? `/publicar/${id}` : `/videos/${id}`;

export type VideoListItem = {
  id: string;
  title: string;
  content_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  /** upload: enviado pronto, aberto em Publicar vídeo. */
  origin: VideoOrigin;
  style: string | null;
  version_label: string | null;
  product: { id: string; name: string; platform: Platform };
};

export type VideoIssue = Omit<Issue, "field"> & { field: string };
export type Video = VideoListItem & {
  target_seconds: number | null;
  versions: { id: string; title: string; version_label: string | null }[];
  spec: VideoSpec;
  media: Media[];
  issues: VideoIssue[];
  problems: string[];
};

export const JOB_STATUS = {
  queued: "Na fila",
  running: "Gerando",
  succeeded: "Pronto",
  failed: "Falhou",
  canceled: "Cancelado",
} as const;
export const JOB_KIND = { preview: "Prévia", export: "MP4 final" } as const;

export type VideoJob = {
  id: string;
  video: { id: string; title: string; origin: VideoOrigin };
  kind: keyof typeof JOB_KIND;
  status: keyof typeof JOB_STATUS;
  progress: number;
  revision: number;
  media: { title: string; license: string; attribution: string | null }[];
  error_message: string | null;
  error_detail: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  size_bytes: number | null;
  width: number | null;
  height: number | null;
  duration_ms: number | null;
  has_sound: boolean | null;
  file_available: boolean;
  removal_reason: "user" | "retention" | null;
};

export const isActive = (job: VideoJob) => job.status === "queued" || job.status === "running";
export const MAX_SECONDS = 180;
export const MAX_SCENES = 30;
export const totalSeconds = (scenes: Scene[]) =>
  Math.round(scenes.reduce((sum, scene) => sum + scene.seconds, 0) * 10) / 10;
