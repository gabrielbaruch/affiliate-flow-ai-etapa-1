"use client";

import Link from "@/modules/shell/link";
import { useState } from "react";

import { formatDateTime } from "@/lib/format";

import {
  exportUrl,
  MAX_PER_PACKAGE,
  NETWORK_LABELS,
  POST_STATUS,
  type PostListItem,
} from "./types";

/** Lista com seleção: os aprovados podem ser baixados juntos, em um pacote só. */
export function PostTable({ posts, selectable }: { posts: PostListItem[]; selectable: boolean }) {
  const [selected, setSelected] = useState<string[]>([]);
  const approved = posts.filter(({ status }) => status === "approved");

  function toggle(id: string) {
    setSelected((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  }

  return (
    <>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {selectable && <th>Baixar</th>}
              <th>Publicação</th>
              <th>Rede</th>
              <th>Situação</th>
              <th>Produto</th>
              <th>Atualizada em</th>
            </tr>
          </thead>
          <tbody>
            {posts.map((post) => (
              <tr key={post.id}>
                {selectable && (
                  <td>
                    {post.status === "approved" && (
                      <input
                        type="checkbox"
                        className="select-row"
                        aria-label={`Selecionar ${post.title}, ${NETWORK_LABELS[post.network]}`}
                        checked={selected.includes(post.id)}
                        disabled={
                          !selected.includes(post.id) && selected.length >= MAX_PER_PACKAGE
                        }
                        onChange={() => toggle(post.id)}
                      />
                    )}
                  </td>
                )}
                <td className="break">
                  <Link href={`/publicacoes/${post.id}`}>{post.title}</Link>
                </td>
                <td>{NETWORK_LABELS[post.network]}</td>
                <td>{POST_STATUS[post.status]}</td>
                <td>
                  <Link href={`/produtos/${post.product.id}`}>{post.product.name}</Link>
                </td>
                <td>{formatDateTime(post.updated_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {selectable && approved.length > 0 && (
        <p className="block">
          {selected.length > 0 ? (
            <a className="button" href={exportUrl(selected)}>
              Baixar pacote com {selected.length}
            </a>
          ) : (
            <span className="muted">
              Marque os aprovados para baixar em um pacote só, até {MAX_PER_PACKAGE} por vez.
            </span>
          )}
        </p>
      )}
    </>
  );
}
