import type { Platform } from "@/modules/products/types";

export type Assistant = {
  platform: Platform;
  portal_url: string;
  portal_label: string;
  steps: string[];
  batch_note: string;
  automatic_unavailable_reason: string;
};

export type Conversion = {
  id: string;
  product: { id: string; name: string; deleted_at: string | null };
  platform: Platform;
  status: "open" | "completed" | "cancelled";
  original_url: string;
  converted_url: string | null;
  created_at: string;
  closed_at: string | null;
};

export type Match = {
  line: number;
  url: string;
  kind: "identified" | "order" | "unknown" | "refused";
  conversion_id: string | null;
  message: string | null;
};

export type MatchResult = { matches: Match[]; ignored_lines: number };

/** Quantos pedidos cabem em uma conversão. */
export const MAX_BATCH = 100;
