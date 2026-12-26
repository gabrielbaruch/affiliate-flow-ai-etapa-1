import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";

import { publicGet } from "@/lib/api-server";
import { PUBLIC_SOURCE, StoreItem } from "@/modules/landing/storefront";
import type { PublicLanding } from "@/modules/landing/types";

type Props = { params: Promise<{ id: string }> };

const getItem = cache(async (id: string) => {
  const { items } = await publicGet<PublicLanding>("/landing");
  return items.find((item) => item.id === id) ?? notFound();
});

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const item = await getItem((await params).id);
  return { title: item.name, description: item.description || undefined };
}

export default async function OfferPage({ params }: Props) {
  const item = await getItem((await params).id);
  return <StoreItem item={item} source={PUBLIC_SOURCE} back="/ofertas" />;
}
