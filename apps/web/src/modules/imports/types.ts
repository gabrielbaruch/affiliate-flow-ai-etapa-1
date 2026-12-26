import type { FieldCheck, Platform } from "@/modules/products/types";

export type RowStatus = "new" | "duplicate" | "error";
export const ROW_STATUS: Record<RowStatus, string> = {
  new: "Nova",
  duplicate: "Repetida",
  error: "Com erro",
};

type Values = {
  name: string | null;
  description: string | null;
  price: string | null;
  image_url: string | null;
  seller: string | null;
  rating: string | null;
  commission_percent: string | null;
};

export type PreviewRow = {
  line: number;
  status: RowStatus;
  messages: string[];
  warnings: string[];
  url: string;
  platform: Platform | null;
  product_url: string | null;
  external_id: string | null;
  affiliate_url: string | null;
  product_id: string | null;
  product_name: string | null;
  category_name: string | null;
  values: Values | null;
  pending: string[];
};

export type ProductPreview = {
  label: string;
  digest: string;
  counts: Record<RowStatus, number>;
  ignored_columns: string[];
  rows: PreviewRow[];
};

export type Batch = {
  id: string;
  source: "urls" | "csv";
  label: string;
  created_count: number;
  skipped_count: number;
  created_at: string;
  undone_at: string | null;
};

export type ImportItem = Values & {
  id: string;
  batch_id: string;
  line: number;
  status: "pending" | "completed" | "discarded";
  platform: Platform;
  product_url: string | null;
  external_id: string | null;
  affiliate_url: string | null;
  product: { id: string; name: string; deleted_at: string | null } | null;
  category: { id: string; name: string } | null;
  field_checks: Record<string, FieldCheck>;
  created_at: string;
  pending: string[];
  ready: boolean;
};

export type ReadyResult = {
  completed: number;
  failures: { id: string; label: string; message: string }[];
  remaining: number;
};

/** Endereço curto o bastante para uma tabela, sem o protocolo e os parâmetros. */
export const shortUrl = (url: string) => {
  const clean = url.replace(/^https?:\/\/(www\.)?/, "").replace(/\?.*$/, "");
  return clean.length > 70 ? `${clean.slice(0, 67)}…` : clean;
};
