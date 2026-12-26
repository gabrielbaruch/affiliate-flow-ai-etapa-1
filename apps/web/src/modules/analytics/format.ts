import { formatDate, formatNumber, formatPrice } from "@/lib/format";

import type { Bucket, Metric } from "./types";

export function formatMetric(metric: Metric, value: number | string | null): string {
  if (value === null) return "Sem dado";
  return metric === "commission" ? formatPrice(String(value)) : formatNumber(value);
}

export const formatPeriod = ({ start, end }: Pick<Bucket, "start" | "end">) =>
  start === end ? formatDate(start) : `${formatDate(start)} a ${formatDate(end)}`;

/** Data de hoje em Brasília menos alguns dias, no formato da API. */
export function daysAgo(days: number): string {
  const date = new Date(Date.now() - days * 24 * 60 * 60 * 1000);
  return date.toLocaleDateString("en-CA", { timeZone: "America/Sao_Paulo" });
}
