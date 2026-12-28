"use client";

import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { Product } from "@/modules/products/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import { PhotoFields } from "./photo-fields";
import { type Right, sendPhotos } from "./photos";

type Props = {
  product: Product;
  hasPhotos: boolean;
  onSaved: (product: Product) => void;
};

/** Só o que muda o anúncio: nome, características e fotos. */
export function ProductFixes({ product, hasPhotos, onSaved }: Props) {
  const [files, setFiles] = useState<File[]>([]);
  const [right, setRight] = useState<Right | "">("");
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError("");
    setProgress("Salvando…");
    const result = await apiSend<Product>("PATCH", `/products/${product.id}`, {
      name: String(form.get("name")).trim(),
      features: String(form.get("features"))
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean),
      base_updated_at: product.updated_at,
    });
    if (!result.ok) {
      setProgress("");
      return setError(result.message);
    }
    if (files.length > 0 && right) {
      const { failed, reason } = await sendPhotos(product.id, files, right, setProgress);
      setFiles(failed);
      if (failed.length > 0) setError(`${reason} O restante foi salvo.`);
    }
    setProgress("");
    onSaved(result.data);
  }

  return (
    <details>
      <summary>Corrigir nome, características ou fotos</summary>
      <form method="post" onSubmit={handleSubmit}>
        <label htmlFor="fix-name">Nome no anúncio</label>
        <input
          id="fix-name"
          name="name"
          defaultValue={product.name}
          minLength={2}
          maxLength={200}
          required
        />
        <label htmlFor="fix-features">Características que o anúncio informa, uma por linha</label>
        <textarea
          id="fix-features"
          name="features"
          rows={5}
          defaultValue={product.features.join("\n")}
        />
        <PhotoFields
          key={`${product.updated_at}-${hasPhotos}`}
          files={files}
          right={right}
          onFiles={setFiles}
          onRight={setRight}
        />
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <SubmitButton disabled={progress !== ""}>
          {progress || "Salvar e analisar de novo"}
        </SubmitButton>
      </form>
    </details>
  );
}
