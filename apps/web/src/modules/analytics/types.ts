import type { Platform } from "@/modules/products/types";

export const SOURCE_LABELS = {
  tiktok: "TikTok",
  instagram: "Instagram",
  shopee: "Shopee",
  mercado_livre: "Mercado Livre",
  other: "Outra",
} as const;
export type Source = keyof typeof SOURCE_LABELS;

export const METRIC_LABELS = {
  views: "Visualizações",
  clicks: "Cliques",
  sales: "Vendas",
  commission: "Comissão",
} as const;
export type Metric = keyof typeof METRIC_LABELS;
export const METRICS = Object.keys(METRIC_LABELS) as Metric[];

/** Nulo quer dizer que nenhum registro informa o número. É diferente de zero. */
export type Numbers = {
  views: number | null;
  clicks: number | null;
  sales: number | null;
  commission: string | null;
};
export type Totals = Numbers & { records: number };
export type Rate = { value: string | null; records: number };
export type Bucket = Totals & { start: string; end: string };
export type Group = Totals & { id: string | null; label: string | null; deleted: boolean };

export type Summary = {
  totals: Totals;
  click_rate: Rate;
  sale_rate: Rate;
  commission_per_sale: Rate;
  grain: "day" | "week" | "month" | "year";
  series: Bucket[];
  by_product: Group[];
  by_video: Group[];
  by_source: (Totals & { source: Source })[];
};

export type ProductOption = {
  id: string;
  name: string;
  platform: Platform;
  deleted_at: string | null;
};
export type VideoOption = { id: string; title: string; deleted_at: string | null };
export type Options = { products: ProductOption[]; videos: VideoOption[] };

export type Entry = Numbers & {
  id: string;
  occurred_on: string;
  source: Source;
  product: ProductOption | null;
  video: VideoOption | null;
  evidence: string | null;
  import_id: string | null;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  warnings: string[];
};

export const ROW_STATUS = {
  new: "Nova",
  duplicate: "Repetida",
  conflict: "Em conflito",
  error: "Com erro",
} as const;
export type RowStatus = keyof typeof ROW_STATUS;

export type ImportRow = {
  line: number;
  status: RowStatus;
  messages: string[];
  warnings: string[];
  cells: Record<string, string>;
  values: (Numbers & { occurred_on: string; source: Source; evidence: string | null }) | null;
  product_name: string | null;
  video_title: string | null;
};

export type ImportPreview = {
  filename: string;
  digest: string;
  counts: Record<RowStatus, number>;
  ignored_columns: string[];
  already_imported_at: string | null;
  totals: Totals;
  rows: ImportRow[];
};

export type ImportRecord = {
  id: string;
  filename: string;
  created_count: number;
  skipped_count: number;
  created_at: string;
  undone_at: string | null;
};

export const FILTERS = ["start", "end", "product_id", "video_id", "source", "platform"];
