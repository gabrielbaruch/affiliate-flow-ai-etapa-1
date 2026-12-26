import type { Metadata } from "next";
import { cache } from "react";

import { publicGet } from "@/lib/api-server";
import { PUBLIC_SOURCE, Storefront } from "@/modules/landing/storefront";
import type { PublicLanding } from "@/modules/landing/types";

// Título e página usam a mesma leitura.
const getPage = cache(() => publicGet<PublicLanding>("/landing"));

export async function generateMetadata(): Promise<Metadata> {
  const { title, intro } = await getPage();
  return { title, description: intro || undefined };
}

export default async function OffersPage() {
  return <Storefront page={await getPage()} source={PUBLIC_SOURCE} />;
}
