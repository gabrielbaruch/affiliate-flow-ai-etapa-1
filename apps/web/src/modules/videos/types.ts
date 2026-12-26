import type { Issue } from "@/modules/content/types";
import type { Media } from "@/modules/media/types";
import type { Platform } from "@/modules/products/types";

export type Scene = {
  media_id: string | null;
  seconds: number;
  text: string;
  caption: string;
  fit: "cover" | "contain";
  motion: boolean;
  clip_start: number;
  clip_volume: number;
};

export type VideoSpec = {
  template: string;
  disclosure: boolean;
  scenes: Scene[];
  narration_id: string | null;
  narration_volume: number;
  soundtrack_id: string | null;
  soundtrack_volume: number;
};

export type VideoTemplate = { key: string; label: string; description: string };

export type VideoListItem = {
  id: string;
  title: string;
  content_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  product: { id: string; name: string; platform: Platform };
};

export type VideoIssue = Omit<Issue, "field"> & { field: string };
export type Video = VideoListItem & {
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
  video: { id: string; title: string };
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
};

export const isActive = (job: VideoJob) => job.status === "queued" || job.status === "running";
export const MAX_SECONDS = 180;
export const MAX_SCENES = 30;
export const totalSeconds = (scenes: Scene[]) =>
  Math.round(scenes.reduce((sum, scene) => sum + scene.seconds, 0) * 10) / 10;
