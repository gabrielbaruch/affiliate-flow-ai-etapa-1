import type { Network } from "@/modules/posts/types";
import type { Platform } from "@/modules/products/types";

export const PUBLICATION_STATUS = {
  waiting: "Na fila",
  sending: "Enviando",
  processing: "A rede está processando",
  publishing: "Concluindo o envio",
  uncertain: "Resultado incerto",
  inbox: "Rascunho no aplicativo",
  published: "Publicada",
  failed: "Falhou",
  missed: "Perdeu o horário",
  canceled: "Cancelada",
} as const;
export type PublicationStatus = keyof typeof PUBLICATION_STATUS;

export const MODES = {
  direct: "Publicação direta por API",
  draft: "Rascunho no aplicativo da rede",
  manual: "Publicada por você",
} as const;
export type Mode = keyof typeof MODES;

/** Situações que mudam sozinhas em segundos. */
export const MOVING: PublicationStatus[] = ["sending", "processing", "publishing"];
export const FAILURES: PublicationStatus[] = ["failed", "missed", "uncertain"];

export type Account = {
  id: string;
  name: string;
  state: string;
  validated: boolean;
  modes: Mode[];
  problem: string | null;
};

export type NetworkSetting = {
  network: Network;
  label: string;
  publishing_enabled: boolean;
  scheduling_enabled: boolean;
  can_schedule: boolean;
  publishing_blocked: string | null;
  scheduling_blocked: string | null;
  accounts: Account[];
};

export type Central = { publisher_alive: boolean; networks: NetworkSetting[] };

export type ReadyPost = {
  id: string;
  network: Network;
  title: string;
  caption: string;
  hashtags: string[];
  link_url: string;
  video_job_id: string;
  product: { id: string; name: string; platform: Platform };
};

export type Creator = {
  name: string;
  privacy_levels: Record<string, string>;
  comment_allowed: boolean;
  duet_allowed: boolean;
  stitch_allowed: boolean;
  max_seconds: number;
};

export type Publication = {
  id: string;
  post_id: string;
  title: string;
  product: { id: string; name: string; platform: Platform };
  network: Network;
  mode: Mode;
  status: PublicationStatus;
  scheduled: boolean;
  due_at: string;
  account_name: string | null;
  text: string;
  link_url: string;
  video_job_id: string;
  media_id: string | null;
  permalink: string | null;
  message: string | null;
  source: "platform" | "admin" | null;
  created_at: string;
  finished_at: string | null;
  can_cancel: boolean;
  can_check: boolean;
  can_resolve: boolean;
  can_validate: boolean;
};

export type PublicationDetail = Publication & {
  events: {
    status: PublicationStatus;
    message: string | null;
    created_at: string;
  }[];
};

export function statusText({ status, scheduled, source }: Publication): string {
  if (status === "waiting" && scheduled) return "Agendada";
  if (status === "published")
    return source === "platform"
      ? "Publicada, confirmada pela rede"
      : "Publicada, informada por você";
  return PUBLICATION_STATUS[status];
}
