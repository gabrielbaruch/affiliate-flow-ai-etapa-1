export const KIND_LABELS = { image: "Imagem", video: "Vídeo", audio: "Áudio" } as const;

export const ORIGIN_LABELS = {
  own: "Produção própria",
  platform_affiliate_material: "Material do programa de afiliados",
  seller: "Vendedor ou fabricante",
  stock_library: "Banco de mídia",
  other: "Outra origem",
} as const;

export const LICENSE_LABELS = {
  own_rights: "Direitos próprios",
  affiliate_program_terms: "Termos do programa de afiliados",
  written_permission: "Autorização por escrito",
  commercial_license: "Licença comercial",
  cc_by: "Creative Commons CC BY",
  public_domain: "Domínio público ou CC0",
} as const;

export type Media = {
  id: string;
  title: string;
  kind: keyof typeof KIND_LABELS;
  content_type: string;
  size_bytes: number;
  width: number | null;
  height: number | null;
  duration_ms: number | null;
  origin: keyof typeof ORIGIN_LABELS;
  source_url: string | null;
  license: keyof typeof LICENSE_LABELS;
  license_note: string | null;
  attribution: string | null;
  license_expires_on: string | null;
  license_expired: boolean;
  license_proven: boolean;
  proof_sent_at: string | null;
  rights_confirmed_at: string;
  created_at: string;
  deleted_at: string | null;
};

export type ProductRef = { id: string; name: string };
export type MediaDetail = Media & { products: ProductRef[] };

/** Vídeos da Etapa 3 só ganham miniatura quando usados pela primeira vez. */
export const hasThumbnail = (media: Media) =>
  !media.deleted_at &&
  (media.kind === "image" || (media.kind === "video" && media.duration_ms !== null));

export const coverImage = (media: Media[]) =>
  media.find((item) => item.kind === "image" && !item.license_expired);
