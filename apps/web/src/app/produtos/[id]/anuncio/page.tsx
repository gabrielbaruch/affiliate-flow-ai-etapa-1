import { redirect } from "next/navigation";

import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { AdStudio } from "@/modules/ads/ad-studio";
import type { AdText } from "@/modules/ads/types";
import { requireAdmin } from "@/modules/auth/session";
import type { Product } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";
import type { VoiceStatus } from "@/modules/studio/types";

type Props = { params: Promise<{ id: string }>; searchParams: SearchParams };

export default async function AdPage({ params, searchParams }: Props) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const { existente } = await pickParams(searchParams, ["existente"]);
  const product = await apiGet<Product>(`/products/${id}`);
  if (product.deleted_at) redirect(`/produtos/${id}`);
  const [texts, voices] = await Promise.all([
    apiGet<AdText[]>(`/products/${id}/ads`),
    apiGet<VoiceStatus>("/voices"),
  ]);
  return (
    <AppShell
      admin={admin}
      current="/produtos"
      title={product.name}
      action={<Link href={`/produtos/${id}`}>Dados e histórico do produto</Link>}
    >
      {existente && (
        <p className="notice" role="status">
          Este produto já estava cadastrado. Os dados foram recuperados, nada foi duplicado.
        </p>
      )}
      <AdStudio
        product={product}
        initialTexts={texts}
        voice={voices.unavailable_reason ? null : (voices.voices[0]?.key ?? null)}
      />
    </AppShell>
  );
}
