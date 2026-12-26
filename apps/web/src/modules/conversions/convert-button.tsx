"use client";

import { ActionButton } from "@/modules/shell/action-button";
import type { Platform } from "@/modules/products/types";

/** Na página do produto: separa o produto e leva ao assistente. */
export function ConvertButton({ productId, platform }: { productId: string; platform: Platform }) {
  return (
    <ActionButton
      method="POST"
      path="/conversions"
      body={{ product_ids: [productId] }}
      label="Gerar link com o assistente"
      redirectTo={`/links/converter?platform=${platform}`}
    />
  );
}
