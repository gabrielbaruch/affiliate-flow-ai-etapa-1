"use client";

import { useRouter } from "next/navigation";

import { ProductPicker } from "@/modules/products/product-picker";

export function ProductChooser({ path }: { path: "/conteudos/novo" | "/videos/novo" | "/videos/estudio" | "/publicacoes/novo" }) {
  const router = useRouter();
  return (
    <ProductPicker
      label="Para qual produto?"
      exclude={[]}
      onPick={({ id }) => router.push(`${path}?product_id=${id}`)}
    />
  );
}
