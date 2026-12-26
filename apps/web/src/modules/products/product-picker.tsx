"use client";

import { useEffect, useId, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { ProductRef } from "@/modules/media/types";

import type { Page, Platform } from "./types";

type Props = { exclude: string[]; onPick: (product: ProductRef) => void; label: string; platform?: Platform };

export function ProductPicker({ exclude, onPick, label, platform }: Props) {
  const id = useId();
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<ProductRef[] | null>(null);

  useEffect(() => {
    let current = true;
    const timer = setTimeout(async () => {
      const search = new URLSearchParams({ q: query, page_size: "8", sort: "name" });
      if (platform) search.set("platform", platform);
      const result = await apiSend<Page<ProductRef>>("GET", `/products?${search}`);
      if (current) setFound(result.ok ? result.data.items : []);
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query, platform]);

  const options = found?.filter((product) => !exclude.includes(product.id));
  return (
    <div className="picker">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
        placeholder="Pesquisar produto"
        maxLength={200}
      />
      {options?.length === 0 && <p className="muted">Nenhum outro produto encontrado.</p>}
      <div className="chips">
        {options?.map((product) => (
          <button
            key={product.id}
            type="button"
            className="secondary"
            onClick={() => onPick({ id: product.id, name: product.name })}
          >
            {product.name}
          </button>
        ))}
      </div>
    </div>
  );
}
