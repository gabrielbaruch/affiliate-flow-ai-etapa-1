const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const decimal = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
const dateTime = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "America/Sao_Paulo",
});

export const formatPrice = (value: string) => brl.format(Number(value));
export const formatNumber = (value: string | number) => decimal.format(Number(value));
const dateOnly = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeZone: "America/Sao_Paulo",
});

export const formatDateOnly = (value: string) => dateOnly.format(new Date(value));
export const formatDateTime = (value: string) => dateTime.format(new Date(value));

/** Data sem hora ("2026-12-31"), sem conversão de fuso. */
export const formatDate = (value: string) => value.split("-").reverse().join("/");

export const formatSize = (bytes: number) =>
  bytes < 1024 * 1024
    ? `${decimal.format(Math.max(bytes / 1024, 0.1))} KB`
    : `${decimal.format(bytes / 1024 / 1024)} MB`;

export const formatSeconds = (seconds: number) =>
  `${seconds.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s`;

/** Aceita "1.234,56" e "1234.56"; o que sobrar de inválido é recusado pela API. */
export function parseDecimal(raw: string): string | null {
  const text = raw.replace(/^R\$/i, "").replace(/\s/g, "");
  if (!text) return null;
  return text.includes(",") ? text.replaceAll(".", "").replace(",", ".") : text;
}

/** Valor da API para edição em campo de texto, com vírgula. */
export const toInput = (value: string | null | undefined) => (value ?? "").replace(".", ",");
