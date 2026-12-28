import Link from "@/modules/shell/link";

import { formatNumber, formatPrice } from "@/lib/format";

import { coverImage } from "@/modules/media/types";

import { PLATFORM_LABELS, type Product } from "./types";

export function ProductTable({ products }: { products: Product[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Produto</th>
            <th>Plataforma</th>
            <th>Categoria</th>
            <th className="number">Preço</th>
            <th className="number">Comissão</th>
            <th>Link</th>
            <th className="number">Pontuação</th>
          </tr>
        </thead>
        <tbody>
          {products.map((product) => {
            const cover = coverImage(product.media);
            return (
              <tr key={product.id}>
                <td>
                  <div className="product-cell">
                    {cover ? (
                      // eslint-disable-next-line @next/next/no-img-element -- exige o cookie de sessão
                      <img
                        src={`/api/v1/media/${cover.id}/file?size=thumb`}
                        alt=""
                        width={40}
                        height={40}
                      />
                    ) : (
                      <span className="no-image" aria-hidden />
                    )}
                    <Link href={`/produtos/${product.id}`}>{product.name}</Link>
                  </div>
                </td>
                <td>{PLATFORM_LABELS[product.platform]}</td>
                <td>{product.category?.name ?? <span className="muted">Sem categoria</span>}</td>
                <td className="number">
                  {product.price === null ? (
                    <span className="muted">Não informado</span>
                  ) : (
                    formatPrice(product.price)
                  )}
                </td>
                <td className="number">
                  {product.commission_percent === null ? (
                    <span className="muted">Não informada</span>
                  ) : (
                    `${formatNumber(product.commission_percent)}%`
                  )}
                </td>
                <td>{product.links.length ? "Sim" : <span className="muted">Não</span>}</td>
                <td className="number">
                  {product.score.value === null ? (
                    <span className="muted">Sem nota</span>
                  ) : (
                    <strong>{formatNumber(product.score.value)}</strong>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
