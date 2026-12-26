import Link from "@/modules/shell/link";

import { formatDate } from "@/lib/format";

import { NumberCells } from "./number-cell";
import { type Entry, METRIC_LABELS, METRICS, SOURCE_LABELS } from "./types";

export function EntryTable({ entries }: { entries: Entry[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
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
          {entries.map((entry) => (
            <tr key={entry.id}>
              <td>
                <Link href={`/resultados/${entry.id}`}>{formatDate(entry.occurred_on)}</Link>
              </td>
              <td>{SOURCE_LABELS[entry.source]}</td>
              <td className="break">
                {entry.product?.name ?? <span className="muted">Não identificado</span>}
                {entry.video && <div className="muted">{entry.video.title}</div>}
              </td>
              <NumberCells row={entry} />
              <td className="break">
                {entry.evidence ?? <span className="muted">Nenhuma</span>}
                {entry.warnings.map((warning) => (
                  <div key={warning} className="hint">
                    {warning}
                  </div>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
