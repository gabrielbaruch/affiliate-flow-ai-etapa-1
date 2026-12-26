"use client";

import { type KeyboardEvent, type PointerEvent, useId, useState } from "react";

import { formatMetric, formatPeriod } from "./format";
import { type Bucket, type Metric, METRIC_LABELS } from "./types";

const compact = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });

/** Topo do eixo em número redondo, com uma marca no meio. */
function axisTop(max: number, whole: boolean): number {
  if (max <= 0) return 2;
  const half = max / 2;
  const scale = 10 ** Math.floor(Math.log10(half));
  const step = ([1, 1.5, 2, 2.5, 3, 4, 5, 10].find((size) => size * scale >= half) ?? 10) * scale;
  return 2 * (whole ? Math.max(Math.ceil(step), 1) : step);
}

/** Uma medida ao longo do tempo. Intervalo sem registro fica vazio; zero informado tem um traço. */
export function TimeChart({ metric, series }: { metric: Metric; series: Bucket[] }) {
  const id = useId();
  const [active, setActive] = useState<number | null>(null);
  const values = series.map((bucket) => (bucket[metric] === null ? null : Number(bucket[metric])));
  const informed = values.filter((value) => value !== null);
  const label = METRIC_LABELS[metric];
  const first = series[0];
  const last = series.at(-1);
  if (!first || !last || informed.length === 0) {
    return (
      <figure className="chart">
        <figcaption>{label}</figcaption>
        <p className="chart-empty muted">Nenhum registro informa este número.</p>
      </figure>
    );
  }
  const top = axisTop(Math.max(...informed), metric !== "commission");
  const current = active === null ? undefined : series[active];

  function handlePointer(event: PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const position = Math.floor(((event.clientX - box.left) / box.width) * series.length);
    setActive(Math.min(Math.max(position, 0), series.length - 1));
  }

  function handleKey(event: KeyboardEvent) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    setActive((now) => Math.min(Math.max((now ?? -1) + step, 0), series.length - 1));
  }

  return (
    <figure className="chart">
      <figcaption id={id}>{label}</figcaption>
      <p className="sr-only" id={`${id}-hint`}>
        Use as setas para percorrer o período. A tabela abaixo tem os mesmos números.
      </p>
      <div className="chart-body">
        <div className="chart-axis" aria-hidden>
          {[top, top / 2, 0].map((tick) => (
            <span key={tick}>{compact.format(tick)}</span>
          ))}
        </div>
        <div
          className="chart-plot"
          role="group"
          aria-labelledby={id}
          aria-describedby={`${id}-hint`}
          tabIndex={0}
          onPointerMove={handlePointer}
          onPointerDown={handlePointer}
          onPointerLeave={() => setActive(null)}
          onFocus={() => setActive((now) => now ?? 0)}
          onBlur={() => setActive(null)}
          onKeyDown={handleKey}
        >
          {values.map((value, index) => (
            <div
              key={series[index]?.start}
              className={index === active ? "chart-slot active" : "chart-slot"}
            >
              {value !== null && (
                <span className="chart-bar" style={{ height: `${(value / top) * 100}%` }} />
              )}
            </div>
          ))}
          {current && active !== null && (
            <div
              className="chart-tip"
              role="status"
              style={
                active < series.length / 2
                  ? { left: `${(active / series.length) * 100}%` }
                  : { right: `${100 - ((active + 1) / series.length) * 100}%` }
              }
            >
              <strong>{formatMetric(metric, current[metric])}</strong>
              <span>{formatPeriod(current)}</span>
            </div>
          )}
        </div>
        <div className="chart-dates" aria-hidden>
          <span>{formatPeriod({ start: first.start, end: first.start })}</span>
          {series.length > 1 && <span>{formatPeriod({ start: last.end, end: last.end })}</span>}
        </div>
      </div>
    </figure>
  );
}
