"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { parseDecimal, toInput } from "@/lib/format";
import type { Category } from "@/modules/categories/types";
import { AdFields } from "@/modules/products/ad-fields";
import { ProductPicker } from "@/modules/products/product-picker";
import { SubmitButton } from "@/modules/shell/submit-button";

import type { ImportItem } from "./types";

type Props = { item: ImportItem; categories: Category[] };

export function ItemForm({ item, categories }: Props) {
  const router = useRouter();
  const [target, setTarget] = useState(item.product);
  const [productUrl, setProductUrl] = useState(item.product_url ?? "");
  const [affiliateUrl, setAffiliateUrl] = useState(item.affiliate_url ?? "");
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [pending, setPending] = useState(false);
  // O link curto não diz qual é o produto: a pessoa escolhe um ou informa a página.
  const canLink = !productUrl.trim() && affiliateUrl.trim() !== "";
  const linking = target !== null && (canLink || item.product !== null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const register = submitter?.value === "register";
    setPending(true);
    setMessage(null);
    const values = {
      affiliate_url: affiliateUrl.trim() || null,
      ...(!item.product && { product_url: productUrl.trim() || null }),
      ...(!linking && {
        name: text("name") || null,
        price: parseDecimal(text("price")),
        commission_percent: parseDecimal(text("commission_percent")),
        category_id: text("category_id") || null,
        description: text("description") || null,
        seller: text("seller") || null,
        rating: parseDecimal(text("rating")),
        image_url: text("image_url") || null,
      }),
    };
    const saved = await apiSend<ImportItem>("PATCH", `/imports/items/${item.id}`, values);
    if (!saved.ok || !register) {
      setPending(false);
      setMessage({ text: saved.ok ? "Dados salvos na fila." : saved.message, failed: !saved.ok });
      if (saved.ok) router.refresh();
      return;
    }
    const done = await apiSend<ImportItem>("POST", `/imports/items/${item.id}/complete`, {
      official_confirmed: form.get("official_confirmed") === "on",
      product_id: linking && !item.product ? target.id : null,
    });
    setPending(false);
    if (!done.ok) {
      router.refresh();
      return setMessage({ text: done.message, failed: true });
    }
    router.push(`/produtos/${done.data.product?.id}`);
    router.refresh();
  }

  return (
    <form method="post" onSubmit={handleSubmit}>
      {item.product ? (
        <p>
          Produto que vai receber o link: <strong>{item.product.name}</strong>
        </p>
      ) : (
        <>
          <label htmlFor="product_url">URL original (página do produto)</label>
          <input
            id="product_url"
            inputMode="url"
            value={productUrl}
            onChange={(event) => setProductUrl(event.target.value)}
            maxLength={2048}
            placeholder="https://"
          />
        </>
      )}
      <label htmlFor="affiliate_url">URL de afiliado</label>
      <input
        id="affiliate_url"
        inputMode="url"
        value={affiliateUrl}
        onChange={(event) => setAffiliateUrl(event.target.value)}
        maxLength={2048}
        placeholder="https://"
      />

      {!item.product && canLink && (
        <fieldset>
          <legend>De qual produto é este link?</legend>
          {target ? (
            <p>
              <strong>{target.name}</strong>{" "}
              <button type="button" className="secondary" onClick={() => setTarget(null)}>
                Trocar
              </button>
            </p>
          ) : (
            <>
              <ProductPicker
                label="Produto já cadastrado"
                exclude={[]}
                platform={item.platform}
                onPick={(product) => setTarget({ ...product, deleted_at: null })}
              />
              <p className="hint">
                Se o produto ainda não existe, cole a página dele em URL original e preencha os dados.
              </p>
            </>
          )}
        </fieldset>
      )}

      {!linking && (
        <>
          <label htmlFor="name">Nome</label>
          <input id="name" name="name" defaultValue={item.name ?? ""} minLength={2} maxLength={200} />
          <div className="columns">
            <div>
              <label htmlFor="price">Preço (R$)</label>
              <input
                id="price"
                name="price"
                inputMode="decimal"
                defaultValue={toInput(item.price)}
                placeholder="0,00"
              />
            </div>
            <div>
              <label htmlFor="commission_percent">Comissão (%)</label>
              <input
                id="commission_percent"
                name="commission_percent"
                inputMode="decimal"
                defaultValue={toInput(item.commission_percent)}
              />
            </div>
          </div>
          <label htmlFor="category_id">Categoria</label>
          <select id="category_id" name="category_id" defaultValue={item.category?.id ?? ""}>
            <option value="">Sem categoria</option>
            {categories.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
          <AdFields values={item} />
        </>
      )}

      {affiliateUrl.trim() !== "" && (
        <label className="check">
          <input type="checkbox" name="official_confirmed" />
          Gerei este link no programa oficial de afiliados. Necessário para concluir.
        </label>
      )}
      {message && (
        <p
          className={message.failed ? "form-error" : "ok"}
          role={message.failed ? "alert" : "status"}
        >
          {message.text}
        </p>
      )}
      <div className="row-actions">
        <SubmitButton value="register" disabled={pending}>
          {pending ? "Salvando…" : linking ? "Adicionar link ao produto" : "Cadastrar produto"}
        </SubmitButton>
        <SubmitButton value="save" className="secondary" disabled={pending}>
          Salvar e continuar depois
        </SubmitButton>
      </div>
    </form>
  );
}
