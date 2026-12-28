import type { Media } from "@/modules/media/types";

export type Platform = "shopee" | "mercado_livre";

export const PLATFORM_LABELS: Record<Platform, string> = {
  shopee: "Shopee",
  mercado_livre: "Mercado Livre",
};

export type Page<T> = { items: T[]; total: number; page: number; page_size: number };

export type AffiliateLink = {
  id: string;
  product_id: string;
  url: string;
  label: string | null;
  official_confirmed_at: string;
  created_at: string;
};

export type ScoreFactor = {
  key: string;
  label: string;
  points: string | null;
  max_points: string;
  reason: string;
  rule: string;
};

export type FieldCheck = {
  source: "manual" | "csv" | "link" | "suggestion";
  checked_at: string;
};
export const FIELD_SOURCES: Record<FieldCheck["source"], string> = {
  manual: "Digitado no painel",
  csv: "Importado de CSV",
  link: "Lido no link",
  suggestion: "Sugerido pelo sistema",
};

export const PRODUCT_FIELDS: Record<string, string> = {
  name: "nome",
  description: "descrição",
  price: "preço",
  image_url: "imagem",
  category: "categoria",
  seller: "vendedor",
  rating: "avaliação",
  commission_percent: "comissão",
  product_url: "URL original",
  affiliate_url: "URL de afiliado",
  features: "características",
};

export type Product = {
  id: string;
  name: string;
  platform: Platform;
  product_url: string;
  external_id: string;
  category: { id: string; name: string } | null;
  price: string | null;
  commission_percent: string | null;
  values_checked_at: string;
  features: string[];
  description: string | null;
  seller: string | null;
  rating: string | null;
  image_url: string | null;
  field_checks: Record<string, FieldCheck>;
  pending: string[];
  notes: string | null;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  similar: { id: string; name: string }[];
  links: AffiliateLink[];
  media: Media[];
  score: { value: string | null; missing: string[]; factors: ScoreFactor[] };
};
