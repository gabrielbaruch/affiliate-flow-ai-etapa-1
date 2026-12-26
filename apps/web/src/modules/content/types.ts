import type { Platform } from "@/modules/products/types";

export type ContentFields = {
  title: string;
  hook: string;
  script: string;
  cta: string;
  caption: string;
  hashtags: string[];
};

export type Version = ContentFields & {
  number: number;
  origin: "manual" | "generated" | "restored";
  provider: string | null;
  model: string | null;
  restored_from: number | null;
  claims_confirmed_at: string | null;
  created_at: string;
};

export type Issue = {
  kind: "experience" | "testimonial" | "claim" | "number" | "disclosure";
  field: keyof ContentFields;
  excerpt: string;
  message: string;
};

export type ContentListItem = {
  id: string;
  title: string;
  current_version: number;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  product: { id: string; name: string; platform: Platform };
};

export type Content = ContentListItem & { current: Version; issues: Issue[] };

export type Provider = {
  key: string;
  label: string;
  models: { key: string; label: string; description: string; unavailable_reason: string | null }[];
};

export const TEXT_LABELS = {
  title: "Título interno",
  hook: "Gancho",
  script: "Roteiro",
  cta: "CTA",
  caption: "Legenda",
  hashtags: "Hashtags",
} as const;

