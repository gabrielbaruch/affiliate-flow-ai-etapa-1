"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { SubmitButton } from "@/modules/shell/submit-button";

import { PreviewTable } from "./preview-table";
import { type Batch, type ProductPreview, ROW_STATUS, type RowStatus } from "./types";

const STATUSES = Object.keys(ROW_STATUS) as RowStatus[];
const addresses = (count: number) => `${count} ${count === 1 ? "endereço" : "endereços"}`;

export function ImportForm() {
  const router = useRouter();
  const [mode, setMode] = useState<"text" | "file">("text");
  const [sent, setSent] = useState<string | File | null>(null);
  const [preview, setPreview] = useState<ProductPreview | null>(null);
  const [partial, setPartial] = useState(false);
  const [done, setDone] = useState<Batch | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  function reset() {
    setPreview(null);
    setPartial(false);
    setError(null);
  }

  async function check(content: string | File) {
    reset();
    setPending(true);
    const body = new FormData();
    body.set(typeof content === "string" ? "text" : "file", content);
    const result = await apiSend<ProductPreview>("POST", "/imports/preview", body);
    setPending(false);
    if (result.ok) setPreview(result.data);
    else setError(result.message);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const chosen = new FormData(event.currentTarget).get("content");
    if (chosen === null) return;
    // Cópia em memória: salvar a planilha depois não muda o que será confirmado.
    const content =
      typeof chosen === "string"
        ? chosen
        : new File([await chosen.arrayBuffer()], chosen.name, { type: "text/csv" });
    setSent(content);
    await check(content);
  }

  async function confirm() {
    if (sent === null || !preview) return;
    setPending(true);
    setError(null);
    const body = new FormData();
    body.set(typeof sent === "string" ? "text" : "file", sent);
    body.set("digest", preview.digest);
    body.set("accept_partial", String(partial));
    const result = await apiSend<Batch>("POST", "/imports", body);
    setPending(false);
    if (!result.ok) return setError(result.message);
    setPreview(null);
    setSent(null);
    // O formulário volta vazio, para não importar o mesmo de novo.
    setDone(result.data);
    router.refresh();
  }

  const fresh = preview?.counts.new ?? 0;
  const skipped = preview ? preview.rows.length - fresh : 0;
  return (
    <>
      <div className="chips">
        {(["text", "file"] as const).map((option) => (
          <button
            key={option}
            type="button"
            className={mode === option ? "" : "secondary"}
            aria-pressed={mode === option}
            onClick={() => {
              setMode(option);
              reset();
            }}
          >
            {option === "text" ? "Colar endereços" : "Enviar CSV"}
          </button>
        ))}
      </div>
      <form
        key={`${mode}-${done?.id ?? ""}`}
        method="post"
        onSubmit={handleSubmit}
        className="narrow block"
      >
        {mode === "text" ? (
          <>
            <label htmlFor="content">Endereços, um por linha</label>
            <textarea
              id="content"
              name="content"
              rows={6}
              maxLength={200000}
              onChange={reset}
              aria-describedby="content-hint"
              required
            />
            <p className="hint" id="content-hint">
              Páginas de produto ou links de afiliado da Shopee e do Mercado Livre. O sistema lê só o
              endereço: não abre a página.
            </p>
          </>
        ) : (
          <>
            <label htmlFor="content">Arquivo CSV</label>
            <input
              id="content"
              name="content"
              type="file"
              accept=".csv,text/csv,text/plain"
              onChange={reset}
              aria-describedby="content-hint"
              required
            />
            <p className="hint" id="content-hint">
              Preencha o <a href="/api/v1/imports/template">modelo de planilha</a>. Só o endereço é
              obrigatório; deixe em branco o que não souber.
            </p>
          </>
        )}
        <SubmitButton disabled={pending}>
          {pending && !preview ? "Conferindo…" : "Ver prévia"}
        </SubmitButton>
      </form>
      {error && (
        <p className="form-error" role="alert">
          {error}{" "}
          {preview && sent !== null && (
            <button type="button" className="secondary" onClick={() => check(sent)}>
              Atualizar prévia
            </button>
          )}
        </p>
      )}
      {done && !preview && !error && (
        <p className="ok" role="status">
          Importação concluída: {addresses(done.created_count)} na fila abaixo.
        </p>
      )}
      {preview && (
        <section className="block" aria-labelledby="preview-title">
          <h2 id="preview-title">Prévia</h2>
          <p>
            <strong>Nada foi gravado ainda.</strong> Confira antes de confirmar.
          </p>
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
          <PreviewTable key={preview.digest} rows={preview.rows} />
          {fresh === 0 ? (
            <p className="notice">Não há endereço novo para importar.</p>
          ) : (
            <div className="block">
              {skipped > 0 && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={partial}
                    onChange={(event) => setPartial(event.target.checked)}
                  />
                  Entendi que {addresses(skipped)} {skipped === 1 ? "ficará" : "ficarão"} de fora.
                </label>
              )}
              <button
                type="button"
                onClick={confirm}
                disabled={pending || (skipped > 0 && !partial)}
              >
                {pending ? "Gravando…" : `Importar ${addresses(fresh)}`}
              </button>
            </div>
          )}
        </section>
      )}
    </>
  );
}
