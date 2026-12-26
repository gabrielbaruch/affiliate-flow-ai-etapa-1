import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { ConversionHistory } from "@/modules/conversions/conversion-history";
import { Converter } from "@/modules/conversions/converter";
import { ProductChooser } from "@/modules/conversions/product-chooser";
import { type Assistant, type Conversion, MAX_BATCH } from "@/modules/conversions/types";
import { type Page, PLATFORM_LABELS, type Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";
import { Pagination } from "@/modules/shell/pagination";

const PATH = "/links/converter";

export default async function ConverterPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["platform", "page"]);
  const platform = params.platform === "mercado_livre" ? "mercado_livre" : "shopee";
  const [assistants, open, history, products] = await Promise.all([
    apiGet<Assistant[]>("/conversions/assistants"),
    apiGet<Page<Conversion>>(
      `/conversions?platform=${platform}&status=open&page_size=${MAX_BATCH}`,
    ),
    apiGet<Page<Conversion>>(
      `/conversions?platform=${platform}&status=completed&page_size=20&page=${encodeURIComponent(params.page ?? "1")}`,
    ),
    apiGet<Page<Product>>(
      `/products?platform=${platform}&has_link=false&page_size=${MAX_BATCH}`,
    ),
  ]);
  const assistant = assistants.find((item) => item.platform === platform);
  if (!assistant) throw new Error("Assistente não encontrado");
  const separated = new Set(open.items.map((item) => item.product.id));
  const waiting = products.items.filter((product) => !separated.has(product.id));
  const room = MAX_BATCH - open.total;

  return (
    <AppShell
      admin={admin}
      current="/links"
      title="Gerar links de afiliado"
      action={<Link href="/links">Voltar aos links</Link>}
    >
      <nav className="presets" aria-label="Plataforma">
        {Object.entries(PLATFORM_LABELS).map(([value, label]) => (
          <Link
            key={value}
            href={`${PATH}?platform=${value}`}
            aria-current={value === platform ? "page" : undefined}
          >
            {label}
          </Link>
        ))}
      </nav>
      <section aria-labelledby="how-title">
        <h2 id="how-title">Como fazer</h2>
        <ol>
          {assistant.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        <p>{assistant.batch_note}</p>
        <p className="muted">
          O sistema não entra na sua conta nem gera o link. {assistant.automatic_unavailable_reason}
        </p>
      </section>
      <section className="block" aria-labelledby="choose-title">
        <h2 id="choose-title">1. Produtos sem link</h2>
        {waiting.length === 0 ? (
          <p className="muted">Nenhum produto sem link fora da lista abaixo.</p>
        ) : room <= 0 ? (
          <p className="muted">Já há {MAX_BATCH} separados. Conclua alguns antes de continuar.</p>
        ) : (
          <ProductChooser
            key={waiting.map(({ id }) => id).join()}
            products={waiting.slice(0, room).map(({ id, name }) => ({ id, name }))}
          />
        )}
      </section>
      <section className="block" aria-labelledby="convert-title">
        <h2 id="convert-title">2. Converter no portal e colar aqui</h2>
        <Converter key={platform} assistant={assistant} open={open.items} />
      </section>
      <section className="block" aria-labelledby="done-title">
        <h2 id="done-title">Links convertidos</h2>
        <ConversionHistory conversions={history.items} />
        <Pagination
          path={PATH}
          params={params}
          page={history.page}
          pageSize={history.page_size}
          total={history.total}
        />
      </section>
    </AppShell>
  );
}
