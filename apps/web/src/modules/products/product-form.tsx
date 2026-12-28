"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useRef, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { parseDecimal, toInput } from "@/lib/format";
import type { Category } from "@/modules/categories/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import { AdFields } from "./ad-fields";
import { PLATFORM_LABELS, type Product } from "./types";

type Props = { categories: Category[]; product?: Product };

/** Outra ação desta mesma tela pode ter atualizado o produto depois do último salvamento. */
const latest = (shown: string, saved: string) =>
  saved && Date.parse(saved) > Date.parse(shown) ? saved : shown;

export function ProductForm({ categories, product }: Props) {
  const router = useRouter();
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [pending, setPending] = useState(false);
  // A versão que está na tela: a API recusa salvar por cima de uma mudança feita em outra aba.
  const saved = useRef("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const values = {
      name: text("name"),
      product_url: text("product_url"),
      category_id: text("category_id") || null,
      price: parseDecimal(text("price")),
      commission_percent: parseDecimal(text("commission_percent")),
      features: text("features")
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean),
      description: text("description") || null,
      seller: text("seller") || null,
      rating: parseDecimal(text("rating")),
      image_url: text("image_url") || null,
      notes: text("notes") || null,
    };
    setPending(true);
    setMessage(null);
    const result = product
      ? await apiSend<Product>("PATCH", `/products/${product.id}`, {
          ...values,
          base_updated_at: latest(product.updated_at, saved.current),
        })
      : await apiSend<Product>("POST", "/products", { ...values, platform: text("platform") });
    if (!result.ok) {
      setPending(false);
      return setMessage({ text: result.message, failed: true });
    }
    // No cadastro, o botão continua desligado até a próxima tela abrir: outro clique repetiria.
    if (!product) return router.push(`/produtos/${result.data.id}`);
    saved.current = result.data.updated_at;
    setPending(false);
    setMessage({ text: "Alterações salvas.", failed: false });
    router.refresh();
  }

  return (
    <form method="post" onSubmit={handleSubmit}>
      <label htmlFor="name">Nome</label>
      <input
        id="name"
        name="name"
        defaultValue={product?.name}
        minLength={2}
        maxLength={200}
        required
      />

      <div className="columns">
        <div>
          <label htmlFor="platform">Plataforma</label>
          <select
            id="platform"
            name="platform"
            defaultValue={product?.platform ?? ""}
            disabled={Boolean(product)}
            required
          >
            <option value="" disabled>
              Escolha
            </option>
            {Object.entries(PLATFORM_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="category_id">Categoria</label>
          <select id="category_id" name="category_id" defaultValue={product?.category?.id ?? ""}>
            <option value="">Sem categoria</option>
            {categories.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <label htmlFor="product_url">URL do produto</label>
      <input
        id="product_url"
        name="product_url"
        inputMode="url"
        defaultValue={product?.product_url}
        maxLength={4000}
        placeholder="https://"
        aria-describedby="product-url-hint"
        required
      />
      <p className="hint" id="product-url-hint">
        O endereço completo da página do anúncio. Pode colar o texto que o aplicativo copia: o
        endereço é retirado dele.
      </p>

      <div className="columns">
        <div>
          <label htmlFor="price">Preço (R$)</label>
          <input
            id="price"
            name="price"
            inputMode="decimal"
            defaultValue={toInput(product?.price)}
            placeholder="0,00"
            required
          />
        </div>
        <div>
          <label htmlFor="commission_percent">Comissão (%)</label>
          <input
            id="commission_percent"
            name="commission_percent"
            inputMode="decimal"
            defaultValue={toInput(product?.commission_percent)}
            aria-describedby="commission-hint"
          />
          <p className="hint" id="commission-hint">
            Copie do painel de afiliados. Se não souber, deixe vazio.
          </p>
        </div>
      </div>

      <label htmlFor="features">Características, uma por linha</label>
      <textarea
        id="features"
        name="features"
        rows={4}
        defaultValue={product?.features.join("\n")}
        aria-describedby="features-hint"
      />
      <p className="hint" id="features-hint">
        Copie só o que está no anúncio. São os únicos atributos usados nos textos gerados.
      </p>

      <AdFields values={product} />

      <label htmlFor="notes">Observações internas</label>
      <textarea
        id="notes"
        name="notes"
        rows={3}
        maxLength={2000}
        defaultValue={product?.notes ?? ""}
      />

      {message && (
        <p
          className={message.failed ? "form-error" : "ok"}
          role={message.failed ? "alert" : "status"}
        >
          {message.text}
        </p>
      )}
      <SubmitButton disabled={pending}>
        {pending ? "Salvando…" : product ? "Salvar alterações" : "Cadastrar produto"}
      </SubmitButton>
    </form>
  );
}
