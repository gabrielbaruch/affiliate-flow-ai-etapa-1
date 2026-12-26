import type { Issue } from "@/modules/content/types";
import type { AffiliateLink, Platform } from "@/modules/products/types";
import type { VideoJob } from "@/modules/videos/types";

export const NETWORK_LABELS = { tiktok: "TikTok", instagram: "Instagram" } as const;
export type Network = keyof typeof NETWORK_LABELS;

export const POST_STATUS = {
  draft: "Rascunho",
  in_review: "Em revisão",
  changes_requested: "Precisa de ajustes",
  approved: "Aprovado",
} as const;
export type PostStatus = keyof typeof POST_STATUS;

export type PostListItem = {
  id: string;
  network: Network;
  title: string;
  status: PostStatus;
  revision: number;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  product: { id: string; name: string; platform: Platform };
};

export type Post = PostListItem & {
  caption: string;
  hashtags: string[];
  content_id: string | null;
  link: AffiliateLink | null;
  video_job: VideoJob | null;
  review_note: string | null;
  approved_at: string | null;
  text: string;
  text_length: number;
  max_text: number;
  issues: Issue[];
  problems: string[];
  warnings: string[];
};

export type ReviewAction = "submit" | "approve" | "request_changes" | "reopen";

export const exportUrl = (ids: string[]) =>
  `/api/v1/post-drafts/export?${new URLSearchParams(ids.map((id) => ["id", id]))}`;
/** Mesmo limite da API. */
export const MAX_PER_PACKAGE = 10;
