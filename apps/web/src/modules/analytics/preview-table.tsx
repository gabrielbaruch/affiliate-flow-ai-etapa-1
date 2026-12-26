"use client";

import { useState } from "react";

import { formatDate } from "@/lib/format";

import { formatMetric } from "./format";
import {
  type ImportRow,
  type Metric,
  METRIC_LABELS,
  METRICS,
  ROW_STATUS,
  SOURCE_LABELS,
} from "./types";

const COLUMNS: Record<Metric, string> = {
  views: "visualizacoes",
  clicks: "cliques",
  sales: "vendas",
  commission: "comissao",
};
const STEP = 100;

/** Linha válida: valores como serão gravados. Com erro: o texto do arquivo. */
function describe({ values, cells, product_name, video_title }: ImportRow) {
  const numbers = METRICS.map((metric) =>
    values ? formatMetric(metric, values[metric]) : cells[COLUMNS[metric]],
  );
  return values
    ? {
        date: formatDate(values.occurred_on),
        source: SOURCE_LABELS[values.source],
        product: product_name ?? "Não identificado",
        video: video_title,
        evidence: values.evidence,
        numbers,
      }
    : {
        date: cells.data,
        source: cells.origem,
        product: cells.produto || cells.codigo_produto,
        video: cells.video || cells.codigo_video,
        evidence: cells.evidencia,
        numbers,
      };
}

export function PreviewTable({ rows }: { rows: ImportRow[] }) {
  const attention = rows.filter((row) => row.status !== "new" || row.warnings.length > 0);
  const [onlyAttention, setOnlyAttention] = useState(attention.length > 0);
  const [limit, setLimit] = useState(STEP);
  const shown = onlyAttention ? attention : rows;
  return (
    <>
      {attention.length > 0 && (
        <div className="chips">
          <button
            type="button"
            className={onlyAttention ? "" : "secondary"}
            aria-pressed={onlyAttention}
            onClick={() => setOnlyAttention(true)}
          >
            Precisam de atenção ({attention.length})
          </button>
          <button
            type="button"
            className={onlyAttention ? "secondary" : ""}
            aria-pressed={!onlyAttention}
            onClick={() => setOnlyAttention(false)}
          >
            Todas ({rows.length})
          </button>
        </div>
      )}
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th className="number">Linha</th>
              <th>Situação</th>
              <th>Data</th>
              <th>Origem</th>
              <th>Produto e vídeo</th>
              {METRICS.map((metric) => (
                <th key={metric} className="number">
                  {METRIC_LABELS[metric]}
                </th>
              ))}
              <th>Evidência</th>
            </tr>
          </thead>
          <tbody>
            {shown.slice(0, limit).map((row) => {
              const cells = describe(row);
              return (
                <tr key={row.line}>
                  <td className="number">{row.line}</td>
                  <td className="break">
                    <strong className={row.status === "new" ? "ok" : "fail"}>
                      {ROW_STATUS[row.status]}
                    </strong>
                    {[...row.messages, ...row.warnings].map((message) => (
                      <div key={message}>{message}</div>
                    ))}
                  </td>
                  <td>{cells.date}</td>
                  <td>{cells.source}</td>
                  <td className="break">
                    {cells.product}
                    {cells.video && <div className="muted">{cells.video}</div>}
                  </td>
                  {cells.numbers.map((value, index) => (
                    <td key={METRICS[index]} className="number">
                      {value}
                    </td>
                  ))}
                  <td className="break">{cells.evidence}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {shown.length > limit && (
        <button type="button" className="secondary" onClick={() => setLimit(limit + STEP)}>
          Mostrar mais ({shown.length - limit} restantes)
        </button>
      )}
    </>
  );
}
