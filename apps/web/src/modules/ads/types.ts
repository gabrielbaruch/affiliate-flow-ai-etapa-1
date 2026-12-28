import type { ContentFields } from "@/modules/content/types";

export type AdStarted = { product_id: string; name: string; created: boolean };

export type Finding = { key: string; label: string; items: string[] };

export type Analysis = {
  product_id: string;
  commercial_name: string;
  confirmed: Finding[];
  suggested: Finding[];
  missing: string[];
  images: number;
};

export type AdKind = "description" | "commercial";
export type AdText = ContentFields & {
  content_id: string;
  kind: AdKind;
  seconds: number | null;
  version: number;
};

/** Links que levam ao anúncio pelo programa de afiliados: pedem a confirmação da origem. */
export const looksLikeAffiliate = (text: string) =>
  /(?:s\.shopee\.com\.br|shope\.ee|meli\.la)\/\w|mercadolivre\.com(?:\.br)?\/(?:sec|social)\//i.test(
    text,
  );
