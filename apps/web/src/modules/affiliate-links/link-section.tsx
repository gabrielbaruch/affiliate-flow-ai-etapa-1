"use client";

import { useState } from "react";

import type { Product } from "@/modules/products/types";
import { ConvertButton } from "@/modules/conversions/convert-button";
import { ActionButton } from "@/modules/shell/action-button";

import { LinkForm } from "./link-form";

export function LinkSection({ product }: { product: Product }) {
  const [editing, setEditing] = useState<string | null>(null);
  const active = !product.deleted_at;

  return (
    <section aria-labelledby="links-title">
      <h2 id="links-title">Links de afiliado</h2>
      {product.links.length === 0 && <p className="muted">Nenhum link cadastrado.</p>}
      <ul className="rows">
        {product.links.map((link) => (
          <li key={link.id}>
            {editing === link.id ? (
              <LinkForm productId={product.id} link={link} onDone={() => setEditing(null)} />
            ) : (
              <div>
                <a href={link.url} target="_blank" rel="noopener noreferrer">
                  {link.url}
                </a>
                {link.label && <p className="muted">{link.label}</p>}
              </div>
            )}
            {active && (
              <div className="row-actions">
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setEditing(editing === link.id ? null : link.id)}
                >
                  {editing === link.id ? "Cancelar" : "Editar link"}
                </button>
                <ActionButton
                  method="DELETE"
                  path={`/affiliate-links/${link.id}`}
                  label="Excluir link"
                  confirm="Excluir este link?"
                />
              </div>
            )}
          </li>
        ))}
      </ul>
      {active && (
        <p>
          <ConvertButton productId={product.id} platform={product.platform} />
        </p>
      )}
      {active && <LinkForm productId={product.id} />}
    </section>
  );
}
