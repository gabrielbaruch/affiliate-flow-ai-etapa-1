import Link from "@/modules/shell/link";

import { formatDate, formatDateTime, formatNumber, formatPrice } from "@/lib/format";
import { SOURCE_LABELS } from "@/modules/analytics/types";
import { KIND_LABELS, LICENSE_LABELS, ORIGIN_LABELS } from "@/modules/media/types";
import { POST_STATUS } from "@/modules/posts/types";
import { MODES, PUBLICATION_STATUS } from "@/modules/publishing/types";
import { PLATFORM_LABELS } from "@/modules/products/types";

type Value = string | string[] | boolean | null;
export type ChangeEvent = {
  id: number;
  entity_type:
    | "product"
    | "affiliate_link"
    | "image"
    | "media"
    | "content"
    | "video"
    | "post_draft"
    | "landing"
    | "landing_item"
    | "metric"
    | "metric_import"
    | "product_import"
    | "category"
    | "connection"
    | "publication"
    | "integration"
    | "security";
  entity_label: string;
  product_id: string | null;
  action: "created" | "updated" | "deleted" | "restored" | "values_confirmed" | "revoked";
  changes: Record<string, { from: Value; to: Value }>;
  created_at: string;
};

const TITLES: Record<string, string> = {
  "metric.created": "Resultado registrado",
  "metric.updated": "Resultado alterado",
  "metric.deleted": "Resultado excluído",
  "metric.restored": "Resultado restaurado",
  "metric_import.created": "CSV de resultados importado",
  "metric_import.deleted": "Importação de resultados desfeita",
  "product_import.created": "Produtos importados",
  "product_import.deleted": "Importação de produtos desfeita",
  "product.created": "Produto cadastrado",
  "product.updated": "Produto alterado",
  "product.deleted": "Produto excluído",
  "product.restored": "Produto restaurado",
  "product.values_confirmed": "Preço e comissão conferidos",
  "affiliate_link.created": "Link adicionado",
  "affiliate_link.updated": "Link alterado",
  "affiliate_link.deleted": "Link excluído",
  "image.created": "Imagem enviada",
  "image.deleted": "Imagem excluída",
  "media.created": "Mídia enviada",
  "media.updated": "Mídia alterada",
  "media.deleted": "Mídia excluída",
  "media.restored": "Mídia restaurada",
  "content.created": "Conteúdo criado",
  "content.updated": "Nova versão de conteúdo",
  "content.deleted": "Conteúdo excluído",
  "content.restored": "Conteúdo restaurado",
  "video.created": "Vídeo criado",
  "video.updated": "Vídeo alterado",
  "video.deleted": "Vídeo excluído",
  "video.restored": "Vídeo restaurado",
  "post_draft.created": "Rascunho de publicação criado",
  "post_draft.updated": "Rascunho de publicação alterado",
  "post_draft.deleted": "Rascunho de publicação excluído",
  "post_draft.restored": "Rascunho de publicação restaurado",
  "landing.updated": "Página pública alterada",
  "landing_item.created": "Produto adicionado à página pública",
  "landing_item.updated": "Produto da página pública alterado",
  "landing_item.deleted": "Produto retirado da página pública",
  "category.created": "Categoria criada",
  "category.updated": "Categoria renomeada",
  "category.deleted": "Categoria excluída",
  "connection.created": "Conta de rede social conectada",
  "connection.updated": "Conta de rede social conectada de novo",
  "connection.revoked": "Acesso à rede social deixou de valer",
  "connection.deleted": "Conta de rede social desconectada",
  "publication.created": "Publicação pedida",
  "publication.updated": "Situação da publicação alterada",
  "integration.updated": "Integração alterada",
  "security.created": "Verificação em duas etapas ativada",
  "security.updated": "Códigos de recuperação alterados",
  "security.deleted": "Verificação em duas etapas desligada",
};

const FIELDS: Record<string, string> = {
  name: "Nome",
  platform: "Plataforma",
  product_url: "URL do produto",
  category: "Categoria",
  price: "Preço",
  commission_percent: "Comissão",
  seller: "Vendedor",
  rating: "Avaliação",
  image_url: "Endereço da imagem",
  notes: "Observações",
  url: "Link",
  label: "Identificação",
  features: "Características",
  title: "Título",
  kind: "Tipo",
  origin: "Origem",
  source_url: "Endereço da fonte",
  license: "Licença",
  license_note: "Detalhes da licença",
  attribution: "Crédito",
  license_expires_on: "Validade da licença",
  license_proof: "Comprovante da licença",
  products: "Produtos",
  version: "Versão",
  caption: "Legenda",
  hashtags: "Hashtags",
  video: "Vídeo",
  occurred_on: "Data",
  source: "Origem dos números",
  product: "Produto",
  views: "Visualizações",
  clicks: "Cliques",
  sales: "Vendas",
  commission: "Comissão",
  evidence: "Evidência",
  records: "Registros",
  status: "Situação",
  review_note: "Observação da revisão",
  intro: "Apresentação",
  published: "Publicada",
  image: "Imagem",
  description: "Descrição",
  show_price: "Mostrar preço",
  visible: "Visível",
  authorization_source: "Autorização",
  authorization_note: "Detalhes da autorização",
  account: "Conta",
  mode: "Forma de envio",
  scheduled_for: "Agendada para",
  permalink: "Endereço na rede",
  publication_status: "Situação",
  publishing_enabled: "Publicação por API",
  scheduling_enabled: "Agendamento",
  validated: "Conta validada",
  file: "Arquivo do vídeo",
  retention: "Limpeza automática",
  recovery_left: "Códigos de recuperação restantes",
};

const VALUE_LABELS: Record<string, Record<string, string>> = {
  platform: PLATFORM_LABELS,
  source: SOURCE_LABELS,
  kind: KIND_LABELS,
  origin: { ...ORIGIN_LABELS, upload: "Enviado pronto" },
  license: LICENSE_LABELS,
  status: POST_STATUS,
  publication_status: PUBLICATION_STATUS,
  mode: MODES,
  // Eventos gravados na Etapa 2.
  authorization_source: {
    own: "Foto própria",
    platform_affiliate_material: "Material do programa de afiliados",
    seller_permission: "Autorização do vendedor ou fabricante",
    licensed: "Imagem licenciada",
  },
};

function show(field: string, value: Value): string {
  if (typeof value === "boolean") return value ? "sim" : "não";
  if (value === null || value.length === 0) return "vazio";
  if (Array.isArray(value)) return value.join("; ");
  if (field === "price" || field === "commission") return formatPrice(value);
  if (field === "commission_percent") return `${formatNumber(value)}%`;
  if (field === "scheduled_for") return formatDateTime(value);
  if (field === "license_expires_on" || field === "occurred_on") return formatDate(value);
  return VALUE_LABELS[field]?.[value] ?? value;
}

type Props = { events: ChangeEvent[]; showEntity?: boolean };

export function HistoryList({ events, showEntity = false }: Props) {
  if (events.length === 0) return <p className="muted">Nenhuma alteração registrada.</p>;
  return (
    <ol className="history">
      {events.map((event) => (
        <li key={event.id}>
          <div className="factor-head">
            <strong>{TITLES[`${event.entity_type}.${event.action}`]}</strong>
            <time dateTime={event.created_at}>{formatDateTime(event.created_at)}</time>
          </div>
          {showEntity &&
            (event.product_id ? (
              <Link href={`/produtos/${event.product_id}`}>{event.entity_label}</Link>
            ) : (
              <span>{event.entity_label}</span>
            ))}
          {Object.entries(event.changes).map(([field, { from, to }]) => (
            <p key={field} className="muted">
              {FIELDS[field] ?? field}:{" "}
              {event.action === "created"
                ? show(field, to)
                : `de ${show(field, from)} para ${show(field, to)}`}
            </p>
          ))}
        </li>
      ))}
    </ol>
  );
}
