/** Topo do eixo em número redondo, com uma marca no meio. */
export function axisTop(max: number, whole: boolean): number {
  if (max <= 0) return 2;
  const half = max / 2;
  const scale = 10 ** Math.floor(Math.log10(half));
  const step = ([1, 1.5, 2, 2.5, 3, 4, 5, 10].find((size) => size * scale >= half) ?? 10) * scale;
  return 2 * (whole ? Math.max(Math.ceil(step), 1) : step);
}
