type ApiError = { loc: (string | number)[]; msg: string };
export type ApiResult<T> = { ok: true; data: T } | {
  ok: false;
  message: string;
  fields?: string[];
  /** Ausente quando a conexão caiu antes da resposta. */
  status?: number;
};

const FIELD_LABELS: Record<string, string> = {
  name: "Nome",
  platform: "Plataforma",
  product_url: "URL do produto",
  category_id: "Categoria",
  price: "Preço",
  commission_percent: "Comissão",
  notes: "Observações",
  link: "Link do produto",
  url: "Link de afiliado",
  label: "Identificação",
  official_confirmed: "Confirmação",
  file: "Arquivo",
  features: "Características",
  title: "Título",
  origin: "Origem",
  source_url: "Endereço da fonte",
  license: "Licença",
  license_note: "Detalhes da licença",
  attribution: "Crédito ao autor",
  license_expires_on: "Validade da licença",
  rights_confirmed: "Direito de uso",
  seller: "Vendedor",
  rating: "Avaliação",
  image_url: "Imagem",
  affiliate_url: "URL de afiliado",
  text: "Endereços",
  pairs: "Links",
  hook: "Gancho",
  script: "Roteiro",
  cta: "CTA",
  caption: "Legenda",
  hashtags: "Hashtags",
  model: "Modelo",
  template: "Modelo",
  scenes: "Cenas",
  narration_id: "Narração",
  soundtrack_id: "Trilha",
  content_id: "Conteúdo",
  video_job_id: "Vídeo",
  link_id: "Link de afiliado",
  media_id: "Imagem",
  networks: "Redes",
  allow_repeated: "Repetido",
  target_seconds: "Duração",
  note: "Observação",
  intro: "Apresentação",
  description: "Descrição",
  occurred_on: "Data",
  source: "Origem dos números",
  views: "Visualizações",
  clicks: "Cliques",
  sales: "Vendas",
  commission: "Comissão",
  evidence: "Evidência",
  product_id: "Produto",
  video_id: "Vídeo",
  situation: "Situação",
  compare_product_id: "Produto comparado",
  compare_name: "Nome do produto comparado",
  before_media_id: "Antes",
  after_media_id: "Depois",
  evidence_note: "Registro",
  evidence_confirmed: "Confirmação",
  scheduled_for: "Horário",
  password: "Senha",
  code: "Código",
  voice: "Voz",
  voice_speed: "Velocidade da fala",
};

function describe(detail: string | ApiError[] | undefined): string {
  if (typeof detail === "string") return detail;
  if (!detail?.length) return "Não foi possível concluir. Tente novamente.";
  return detail
    .map(({ loc, msg }) => {
      const label = loc.map((part) => FIELD_LABELS[String(part)]).find(Boolean);
      return label ? `${label}: ${msg}` : msg;
    })
    .join(" ");
}

export async function apiSend<T = unknown>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  body?: object | FormData | Blob,
): Promise<ApiResult<T>> {
  try {
    const isForm = body instanceof FormData;
    const isPart = body instanceof Blob;
    const response = await fetch(`/api/v1${path}`, {
      method,
      headers:
        body && !isForm
          ? { "Content-Type": isPart ? "application/octet-stream" : "application/json" }
          : undefined,
      body: isForm || isPart ? body : body && JSON.stringify(body),
    });
    if (response.status === 401) {
      // Recarga completa de propósito: descarta tudo o que estava em memória na sessão anterior.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/login");
      return { ok: false, message: "Sua sessão terminou. Entre novamente.", status: 401 };
    }
    const data = response.status === 204 ? null : await response.json().catch(() => null);
    if (response.ok) return { ok: true, data: data as T };
    const fields = Array.isArray(data?.detail)
      ? (data.detail as ApiError[]).map(({ loc }) => String(loc.at(-1)))
      : undefined;
    return { ok: false, message: describe(data?.detail), fields, status: response.status };
  } catch {
    return { ok: false, message: "Sem conexão com o servidor. Tente novamente." };
  }
}
