"use client";

import { useState } from "react";

import { formatMetric } from "./format";
import { NumberCells } from "./number-cell";
import { type Metric, METRIC_LABELS, METRICS, type Totals } from "./types";

type Row = Totals & { key: string; label: string };
type Section = { title: string; rows: Row[] };
const MAX_BARS = 8;

function Bars({ metric, rows }: { metric: Metric; rows: Row[] }) {
  const ranked = rows
    .filter((row) => row[metric] !== null)
    .sort((a, b) => Number(b[metric]) - Number(a[metric]));
  if (ranked.length === 0) return <p className="muted">Nenhum registro informa este número.</p>;
  const max = Math.max(...ranked.map((row) => Number(row[metric])), 1e-9);
  const hidden = ranked.length - MAX_BARS;
  return (
    <>
      <ul className="bars">
        {ranked.slice(0, MAX_BARS).map((row) => (
          <li key={row.key}>
            <span>{row.label}</span>
            <span className="bar-line">
              <span className="bar" style={{ width: `${(Number(row[metric]) / max) * 100}%` }} />
              <span className="bar-value">{formatMetric(metric, row[metric])}</span>
            </span>
          </li>
        ))}
      </ul>
      {hidden > 0 && <p className="muted">Mais {hidden} na tabela.</p>}
    </>
  );
}

/** Os mesmos registros vistos por produto, vídeo e origem, na medida escolhida. */
export function Breakdown({ sections }: { sections: Section[] }) {
  const [metric, setMetric] = useState<Metric>("views");
  return (
    <section className="block" aria-labelledby="breakdown-title">
      <h2 id="breakdown-title">Comparação</h2>
      <div className="chips" role="group" aria-label="Número comparado">
        {METRICS.map((option) => (
          <button
            key={option}
            type="button"
            className={option === metric ? "" : "secondary"}
            aria-pressed={option === metric}
            onClick={() => setMetric(option)}
          >
            {METRIC_LABELS[option]}
          </button>
        ))}
      </div>
      <div className="breakdown">
        {sections.map(({ title, rows }) => (
          <section key={title}>
            <h3>{title}</h3>
            <Bars metric={metric} rows={rows} />
          </section>
        ))}
      </div>
      <details>
        <summary>Ver comparação em tabela</summary>
        {sections.map(({ title, rows }) => (
          <div className="table-scroll" key={title}>
            <table>
              <thead>
                <tr>
                  <th>{title}</th>
                  {METRICS.map((option) => (
                    <th key={option} className="number">
                      {METRIC_LABELS[option]}
                    </th>
                  ))}
                  <th className="number">Registros</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.key}>
                    <td className="break">{row.label}</td>
                    <NumberCells row={row} />
                    <td className="number">{row.records}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </details>
    </section>
  );
}
