import Link from "@/modules/shell/link";

import { formatDateTime } from "@/lib/format";
import type { Page } from "@/modules/products/types";

import type { ContentListItem } from "./types";

type Props = { productId: string; contents: Page<ContentListItem> };

export function ContentSection({ productId, contents }: Props) {
  return (
    <section aria-labelledby="contents-title">
      <h2 id="contents-title">Conteúdos</h2>
      {contents.total === 0 && <p className="muted">Nenhum conteúdo criado.</p>}
      <ul className="rows">
        {contents.items.map((content) => (
          <li key={content.id}>
            <div>
              <Link href={`/conteudos/${content.id}`}>{content.title}</Link>
              <p className="muted">
                Versão {content.current_version}, {formatDateTime(content.updated_at)}
              </p>
            </div>
          </li>
        ))}
      </ul>
      {contents.total > contents.items.length && (
        <p>
          <Link href={`/conteudos?product_id=${productId}`}>Ver todos os conteúdos</Link>
        </p>
      )}
      <Link href={`/conteudos/novo?product_id=${productId}`}>Criar conteúdo para este produto</Link>
    </section>
  );
}
