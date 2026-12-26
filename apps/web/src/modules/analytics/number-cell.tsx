import { formatMetric } from "./format";
import { METRICS, type Numbers } from "./types";

/** As quatro colunas de números, iguais em todas as tabelas de resultados. */
export function NumberCells({ row }: { row: Numbers }) {
  return METRICS.map((metric) => (
    <td key={metric} className={row[metric] === null ? "number muted" : "number"}>
      {formatMetric(metric, row[metric])}
    </td>
  ));
}
