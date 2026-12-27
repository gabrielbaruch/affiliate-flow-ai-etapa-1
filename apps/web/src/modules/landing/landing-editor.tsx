"use client";

import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import { ProductPicker } from "@/modules/products/product-picker";

import { ExportCard } from "./export-card";
import { ItemCard } from "./item-card";
import { SettingsForm } from "./settings-form";
import type { Landing } from "./types";

export function LandingEditor({ landing: initial }: { landing: Landing }) {
  const [landing, setLanding] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function send(method: "POST" | "PUT" | "DELETE", path: string, body?: object) {
    setPending(true);
    setError(null);
    const result = await apiSend<Landing>(method, `/landing${path}`, body);
    setPending(false);
    if (result.ok) setLanding(result.data);
    else setError(result.message);
  }

  function move(index: number, step: -1 | 1) {
    const ids = landing.items.map(({ id }) => id);
    ids.splice(index + step, 0, ...ids.splice(index, 1));
    return send("PUT", "/items/order", { ids });
  }

  return (
    <div className="detail">
      <section aria-labelledby="items-title">
        <h2 id="items-title">Produtos na página</h2>
        <ProductPicker
          label="Adicionar produto"
          exclude={landing.items.map(({ product }) => product.id)}
          onPick={({ id }) => send("POST", "/items", { product_id: id })}
        />
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        {landing.items.length === 0 && (
          <p className="muted">
            Nenhum produto ainda. Os produtos entram ocultos, para você conferir antes de mostrar.
          </p>
        )}
        <ol className="scenes">
          {landing.items.map((item, index) => (
            <ItemCard
              key={item.id}
              item={item}
              first={index === 0}
              last={index === landing.items.length - 1}
              busy={pending}
              onSaved={setLanding}
              onMove={(step) => move(index, step)}
              onRemove={() => {
                if (window.confirm(`Tirar “${item.product.name}” da página?`)) {
                  send("DELETE", `/items/${item.id}`);
                }
              }}
            />
          ))}
        </ol>
      </section>
      <div>
        <SettingsForm landing={landing} onSaved={setLanding} />
        <ExportCard landing={landing} />
      </div>
    </div>
  );
}
