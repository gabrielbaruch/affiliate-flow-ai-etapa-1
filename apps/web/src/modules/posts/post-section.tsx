import Link from "@/modules/shell/link";

import { formatDateTime } from "@/lib/format";
import type { Page } from "@/modules/products/types";

import { NETWORK_LABELS, POST_STATUS, type PostListItem } from "./types";

export function PostSection({
  productId,
  posts,
}: {
  productId: string;
  posts: Page<PostListItem>;
}) {
  return (
    <section aria-labelledby="posts-title">
      <h2 id="posts-title">Publicações</h2>
      {posts.total === 0 && <p className="muted">Nenhum rascunho criado.</p>}
      <ul className="rows">
        {posts.items.map((post) => (
          <li key={post.id}>
            <div>
              <Link href={`/publicacoes/${post.id}`}>
                {NETWORK_LABELS[post.network]}: {post.title}
              </Link>
              <p className="muted">
                {POST_STATUS[post.status]}, {formatDateTime(post.updated_at)}
              </p>
            </div>
          </li>
        ))}
      </ul>
      {posts.total > posts.items.length && (
        <p>
          <Link href={`/publicacoes?product_id=${productId}`}>Ver todos os rascunhos</Link>
        </p>
      )}
      <Link href={`/publicacoes/novo?product_id=${productId}`}>
        Preparar publicação para este produto
      </Link>
    </section>
  );
}
