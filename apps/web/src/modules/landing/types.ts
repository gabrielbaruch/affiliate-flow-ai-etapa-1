import type { Media } from "@/modules/media/types";
import type { AffiliateLink, Platform } from "@/modules/products/types";

export type LandingItem = {
  id: string;
  product: {
    id: string;
    name: string;
    platform: Platform;
    price: string | null;
    values_checked_at: string;
    links: AffiliateLink[];
    media: Media[];
  };
  link_id: string | null;
  media_id: string | null;
  description: string;
  show_price: boolean;
  visible: boolean;
  problems: string[];
  warnings: string[];
};

export type Landing = { title: string; intro: string; published: boolean; items: LandingItem[] };

export type PublicItem = {
  id: string;
  name: string;
  description: string;
  platform: Platform;
  platform_name: string;
  url: string;
  destination: string;
  has_image: boolean;
  image_credit: string | null;
  price: string | null;
  price_checked_at: string | null;
};

export type PublicLanding = { title: string; intro: string; items: PublicItem[] };
