import Link from "@/modules/shell/link";

import { formatDateOnly, formatPrice } from "@/lib/format";

import type { Platform } from "@/modules/products/types";

import type { PublicItem, PublicLanding } from "./types";

// O mesmo conteúdo sai em arquivos por apps/api/app/modules/landing/export.py: mude os dois juntos.
const ARTICLE: Record<Platform, "a" | "o"> = { shopee: "a", mercado_livre: "o" };

type Source = {
  /** Endereço da página de um produto. */
  itemHref: (id: string) => string;
  /** Início do endereço das imagens na API. */
  imageBase: string;
};

function Disclosure() {
  return (
    <p className="store-disclosure">
      <strong>Publicidade.</strong> Os links desta página são de afiliado: se você comprar por eles,
      quem mantém a página pode receber comissão da loja.
    </p>
  );
}

function Price({ item }: { item: PublicItem }) {
  if (!item.price || !item.price_checked_at) {
    return <p className="store-note">Veja o preço no anúncio.</p>;
  }
  return (
    <p className="store-price">
      <strong>{formatPrice(item.price)}</strong>
      <span className="store-note">
        conferido em {formatDateOnly(item.price_checked_at)}, pode ter mudado
      </span>
    </p>
  );
}

function ItemImage({ item, src, large }: { item: PublicItem; src: string; large?: boolean }) {
  if (!item.has_image) return null;
  return (
    // A imagem vem da nossa API, já reduzida; o otimizador do Next.js não se aplica.
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt={item.name} loading={large ? "eager" : "lazy"} />
  );
}

export function Storefront({ page, source }: { page: PublicLanding; source: Source }) {
  return (
    <main className="store">
      <header>
        <h1>{page.title}</h1>
        {page.intro && <p className="store-intro">{page.intro}</p>}
        <Disclosure />
      </header>
      {page.items.length === 0 ? (
        <p>Nenhum produto por aqui no momento.</p>
      ) : (
        <ul className="store-grid">
          {page.items.map((item) => (
            <li key={item.id}>
              <ItemImage item={item} src={`${source.imageBase}/${item.id}/image`} />
              <h2>{item.name}</h2>
              {item.description && <p className="text">{item.description}</p>}
              <Price item={item} />
              <Link className="button" href={source.itemHref(item.id)}>
                Ver detalhes<span className="sr-only"> de {item.name}</span>
              </Link>
              <p className="store-note">
                Link de afiliado, vendido n{ARTICLE[item.platform]} {item.platform_name}
              </p>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}

/** Parada antes da loja: mostra o destino por extenso e só sai com um clique da pessoa. */
export function StoreItem({
  item,
  source,
  back,
}: {
  item: PublicItem;
  source: Source;
  back: string;
}) {
  return (
    <main className="store store-item">
      <p>
        <Link href={back}>Voltar para todos os produtos</Link>
      </p>
      <article>
        {item.has_image && (
          <div>
            <ItemImage item={item} src={`${source.imageBase}/${item.id}/image?size=full`} large />
            {item.image_credit && <p className="store-note">{item.image_credit}</p>}
          </div>
        )}
        <div>
          <h1>{item.name}</h1>
          {item.description && <p className="text">{item.description}</p>}
          <Price item={item} />
          <Disclosure />
          <p>
            O botão abre {ARTICLE[item.platform]} {item.platform_name} em outra aba, no endereço{" "}
            <strong>{item.destination}</strong>. A compra, o pagamento e a entrega são com a loja.
          </p>
          <a
            className="button"
            href={item.url}
            target="_blank"
            rel="sponsored nofollow noopener noreferrer"
          >
            Ir para {ARTICLE[item.platform]} {item.platform_name} (link de afiliado)
          </a>
        </div>
      </article>
    </main>
  );
}

export const PUBLIC_SOURCE: Source = {
  itemHref: (id) => `/ofertas/${id}`,
  imageBase: "/api/v1/public/landing/items",
};
export const PREVIEW_SOURCE: Source = {
  itemHref: (id) => `/pagina/previa?item=${id}`,
  imageBase: "/api/v1/landing/preview/items",
};
