import { formatNumber, formatPrice } from "@/lib/format";

import { Breakdown } from "./breakdown";
import { formatMetric, formatPeriod } from "./format";
import { NumberCells } from "./number-cell";
import { TimeChart } from "./time-chart";
import {
  type Group,
  type Metric,
  METRIC_LABELS,
  METRICS,
  type Rate,
  SOURCE_LABELS,
  type Summary,
} from "./types";

const GRAINS = { day: "dia", week: "semana", month: "mês", year: "ano" };

function basis({ records }: Rate): string {
  return `${records} ${records === 1 ? "registro" : "registros"} com os dois números`;
}

/** Só aparece quando há registros com os dois números. */
function rateText(summary: Summary, metric: Metric): string | null {
  const { click_rate, sale_rate, commission_per_sale } = summary;
  if (metric === "clicks" && click_rate.value !== null)
    return `${formatNumber(click_rate.value)}% das visualizações, em ${basis(click_rate)}`;
  if (metric === "sales" && sale_rate.value !== null)
    return `${formatNumber(sale_rate.value)}% dos cliques, em ${basis(sale_rate)}`;
  if (metric === "commission" && commission_per_sale.value !== null)
    return `${formatPrice(commission_per_sale.value)} por venda, em ${basis(commission_per_sale)}`;
  return null;
}

function named(groups: Group[], none: string) {
  return groups.map((group) => ({
    ...group,
    key: group.id ?? "none",
    label: group.label === null ? none : `${group.label}${group.deleted ? " (excluído)" : ""}`,
  }));
}

export function SummaryView({ summary }: { summary: Summary }) {
  const sections = [
    { title: "Produto", rows: named(summary.by_product, "Sem produto identificado") },
    { title: "Vídeo", rows: named(summary.by_video, "Sem vídeo identificado") },
    {
      title: "Origem dos números",
      rows: summary.by_source.map((row) => ({
        ...row,
        key: row.source,
        label: SOURCE_LABELS[row.source],
      })),
    },
  ];
  return (
    <>
      <dl className="tiles">
        {METRICS.map((metric) => (
          <div key={metric}>
            <dt>{METRIC_LABELS[metric]}</dt>
            <dd className={summary.totals[metric] === null ? "muted" : undefined}>
              {formatMetric(metric, summary.totals[metric])}
            </dd>
            {rateText(summary, metric) && <dd className="hint">{rateText(summary, metric)}</dd>}
          </div>
        ))}
      </dl>
      <section aria-labelledby="time-title">
        <h2 id="time-title">Por {GRAINS[summary.grain]}</h2>
        <div className="charts">
          {METRICS.map((metric) => (
            <TimeChart key={metric} metric={metric} series={summary.series} />
          ))}
        </div>
        <details>
          <summary>Ver período em tabela</summary>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Período</th>
                  {METRICS.map((metric) => (
                    <th key={metric} className="number">
                      {METRIC_LABELS[metric]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {summary.series.map((bucket) => (
                  <tr key={bucket.start}>
                    <td>{formatPeriod(bucket)}</td>
                    <NumberCells row={bucket} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>
      <Breakdown sections={sections} />
    </>
  );
}
