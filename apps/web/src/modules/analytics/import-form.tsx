"use client";

import Link from "@/modules/shell/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { SubmitButton } from "@/modules/shell/submit-button";

import { formatMetric } from "./format";
import { PreviewTable } from "./preview-table";
import {
  type ImportPreview,
  type ImportRecord,
  METRIC_LABELS,
  METRICS,
  ROW_STATUS,
  type RowStatus,
} from "./types";

const STATUSES = Object.keys(ROW_STATUS) as RowStatus[];
const lines = (count: number) => `${count} ${count === 1 ? "linha" : "linhas"}`;

export function ImportForm() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [partial, setPartial] = useState(false);
  const [done, setDone] = useState<ImportRecord | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function check(target: File) {
    setPending(true);
    setError(null);
    setPreview(null);
    setPartial(false);
    setDone(null);
    const body = new FormData();
    body.set("file", target);
    const result = await apiSend<ImportPreview>("POST", "/analytics/imports/preview", body);
    setPending(false);
    if (result.ok) setPreview(result.data);
    else setError(result.message);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const chosen = new FormData(event.currentTarget).get("file");
    if (!(chosen instanceof File)) return;
    // Cópia em memória: salvar a planilha depois não muda o que será confirmado.
    const copy = new File([await chosen.arrayBuffer()], chosen.name, { type: "text/csv" });
    setFile(copy);
    await check(copy);
  }

  async function confirm() {
    if (!file || !preview) return;
    setPending(true);
    setError(null);
    const body = new FormData();
    body.set("file", file);
    body.set("digest", preview.digest);
    body.set("accept_partial", String(partial));
    const result = await apiSend<ImportRecord>("POST", "/analytics/imports", body);
    setPending(false);
    if (!result.ok) return setError(result.message);
    setPreview(null);
    setFile(null);
    setDone(result.data);
    router.refresh();
  }

  const fresh = preview?.counts.new ?? 0;
  const skipped = preview ? preview.rows.length - fresh : 0;
  return (
    <>
      <form method="post" onSubmit={handleSubmit} className="narrow">
        <label htmlFor="file">Arquivo CSV</label>
        <input
          id="file"
          name="file"
          type="file"
          accept=".csv,text/csv,text/plain"
          onChange={() => {
            setPreview(null);
            setError(null);
            setDone(null);
          }}
          required
        />
        <SubmitButton disabled={pending}>
          {pending && !preview ? "Conferindo…" : "Ver prévia"}
        </SubmitButton>
      </form>
      {error && (
        <p className="form-error" role="alert">
          {error}{" "}
          {preview && file && (
            <button type="button" className="secondary" onClick={() => check(file)}>
              Atualizar prévia
            </button>
          )}
        </p>
      )}
      {done && (
        <p className="ok" role="status">
          Importação concluída: {lines(done.created_count)} gravadas.{" "}
          <Link href={`/resultados/registros?import_id=${done.id}`}>Ver registros</Link>
        </p>
      )}
      {preview && (
        <section className="block" aria-labelledby="preview-title">
          <h2 id="preview-title">Prévia de {preview.filename}</h2>
          <p>
            <strong>Nada foi gravado ainda.</strong> Confira as linhas antes de confirmar.
          </p>
          {preview.already_imported_at && (
            <p className="notice">
              Este mesmo arquivo já foi importado em {formatDateTime(preview.already_imported_at)}.
            </p>
          )}
          {preview.ignored_columns.length > 0 && (
            <p className="notice">
              Colunas que não serão lidas: {preview.ignored_columns.join(", ")}.
            </p>
          )}
          <dl className="tiles">
            {STATUSES.map((status) => (
              <div key={status}>
                <dt>{ROW_STATUS[status]}</dt>
                <dd>{preview.counts[status]}</dd>
              </div>
            ))}
          </dl>
          {fresh > 0 && (
            <p>
              Soma das linhas novas:{" "}
              {METRICS.filter((metric) => preview.totals[metric] !== null)
                .map(
                  (metric) =>
                    `${METRIC_LABELS[metric].toLowerCase()} ${formatMetric(metric, preview.totals[metric])}`,
                )
                .join(", ")}
              . Compare com o relatório de origem.
            </p>
          )}
          <PreviewTable key={preview.digest} rows={preview.rows} />
          {fresh === 0 ? (
            <p className="notice">Não há linha nova para gravar.</p>
          ) : (
            <div className="block">
              {skipped > 0 && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={partial}
                    onChange={(event) => setPartial(event.target.checked)}
                  />
                  Entendi que {lines(skipped)} não {skipped === 1 ? "será gravada" : "serão gravadas"}.
                </label>
              )}
              <button
                type="button"
                onClick={confirm}
                disabled={pending || (skipped > 0 && !partial)}
              >
                {pending ? "Gravando…" : `Confirmar e gravar ${lines(fresh)}`}
              </button>
            </div>
          )}
        </section>
      )}
    </>
  );
}
