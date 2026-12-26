import Link from "@/modules/shell/link";
import { notFound } from "next/navigation";

import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { PREVIEW_SOURCE, Storefront, StoreItem } from "@/modules/landing/storefront";
import type { PublicLanding } from "@/modules/landing/types";

export default async function PreviewPage({ searchParams }: { searchParams: SearchParams }) {
  await requireAdmin();
  const { item: id } = await pickParams(searchParams, ["item"]);
  const page = await apiGet<PublicLanding>("/landing/preview");
  const item = page.items.find((candidate) => candidate.id === id);
  if (id && !item) notFound();
  return (
    <>
      <p className="preview-bar">
        Prévia: só você vê esta tela. <Link href="/pagina">Voltar ao painel</Link>
      </p>
      {item ? (
        <StoreItem item={item} source={PREVIEW_SOURCE} back="/pagina/previa" />
      ) : (
        <Storefront page={page} source={PREVIEW_SOURCE} />
      )}
    </>
  );
}
