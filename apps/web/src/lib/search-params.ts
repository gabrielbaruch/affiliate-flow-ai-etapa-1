export type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** Mantém só os parâmetros conhecidos e preenchidos. */
export async function pickParams(source: SearchParams, allowed: string[]) {
  const params = await source;
  const picked: Record<string, string> = {};
  for (const key of allowed) {
    const value = params[key];
    if (typeof value === "string" && value.trim()) picked[key] = value.trim();
  }
  return picked;
}
