"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { CopyButton } from "@/modules/content/copy-button";
import { ActionButton } from "@/modules/shell/action-button";
import Link from "@/modules/shell/link";
import { SubmitButton } from "@/modules/shell/submit-button";

import type { Assistant, Conversion, Match, MatchResult } from "./types";

type Props = { assistant: Assistant; open: Conversion[] };

const count = (total: number, one: string, many: string) => `${total} ${total === 1 ? one : many}`;

export function Converter({ assistant, open }: Props) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [result, setResult] = useState<MatchResult | null>(null);
  /** Pedido escolhido para cada link, na ordem de result.matches. Vazio quer dizer não usar. */
  const [targets, setTargets] = useState<string[]>([]);
  const [label, setLabel] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [pending, setPending] = useState(false);

  function clearResult() {
    setResult(null);
    setConfirmed(false);
    setMessage(null);
  }

  async function handleMatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    clearResult();
    setPending(true);
    const response = await apiSend<MatchResult>("POST", "/conversions/match", {
      platform: assistant.platform,
      conversion_ids: open.map(({ id }) => id),
      text,
    });
    setPending(false);
    if (!response.ok) return setMessage({ text: response.message, failed: true });
    if (response.data.matches.length === 0) {
      return setMessage({ text: "Nenhum link foi encontrado no texto colado.", failed: true });
    }
    setResult(response.data);
    setTargets(response.data.matches.map((match) => match.conversion_id ?? ""));
  }

  const pairs = (result?.matches ?? []).flatMap((match, index) => {
    const conversion_id = targets[index];
    return conversion_id && match.kind !== "refused" ? [{ conversion_id, url: match.url }] : [];
  });
  const repeated = new Set(pairs.map((pair) => pair.conversion_id)).size !== pairs.length;

  async function handleSave() {
    setPending(true);
    setMessage(null);
    const response = await apiSend<Conversion[]>("POST", "/conversions/complete", {
      pairs,
      label: label.trim() || null,
      official_confirmed: true,
    });
    setPending(false);
    if (!response.ok) return setMessage({ text: response.message, failed: true });
    clearResult();
    setText("");
    setLabel("");
    setMessage({
      text: `${count(response.data.length, "link gravado", "links gravados")} nos produtos.`,
      failed: false,
    });
    router.refresh();
  }

  return (
    <>
      {open.length === 0 ? (
        <p className="muted">Nenhum produto separado. Escolha acima os que vai converter.</p>
      ) : (
        <>
          <div className="row-actions">
            <CopyButton
              text={open.map((item) => item.original_url).join("\n")}
              label={open.length === 1 ? "Copiar endereço" : `Copiar os ${open.length} endereços`}
            />
            <a
              className="button"
              href={assistant.portal_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              Abrir o {assistant.portal_label}
            </a>
          </div>
          <ol className="rows">
            {open.map((item) => (
              <li key={item.id}>
                <div>
                  <Link href={`/produtos/${item.product.id}`}>{item.product.name}</Link>
                  {item.product.deleted_at && <p className="fail">Produto excluído. Cancele.</p>}
                  <p className="muted break-all">{item.original_url}</p>
                </div>
                <div className="row-actions">
                  <CopyButton text={item.original_url} label="Copiar" />
                  <ActionButton
                    method="POST"
                    path={`/conversions/${item.id}/cancel`}
                    label="Cancelar"
                  />
                </div>
              </li>
            ))}
          </ol>
          <form method="post" onSubmit={handleMatch} className="narrow block">
            <label htmlFor="converted">Links gerados no portal</label>
            <textarea
              id="converted"
              rows={5}
              maxLength={200000}
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                clearResult();
              }}
              aria-describedby="converted-hint"
              required
            />
            <p className="hint" id="converted-hint">
              Cole um por linha, na mesma ordem da lista acima. Se a linha também tiver a página do
              produto, como em uma planilha, a ordem não importa.
            </p>
            <SubmitButton disabled={pending}>
              {pending && !result ? "Conferindo…" : "Conferir links"}
            </SubmitButton>
          </form>
        </>
      )}
      {result && (
        <section className="block" aria-labelledby="match-title">
          <h3 id="match-title">Confira os pares</h3>
          <p>
            <strong>Nada foi gravado ainda.</strong>
            {result.ignored_lines > 0 &&
              ` ${count(result.ignored_lines, "linha sem link ficou", "linhas sem link ficaram")} de fora.`}
          </p>
          {result.matches.some((match) => match.kind === "order") && (
            <p className="notice">
              Os pares abaixo seguem a ordem da lista. O link curto não mostra o produto: confira no
              portal se a ordem é a mesma.
            </p>
          )}
          <ul className="rows">
            {result.matches.map((match, index) => (
              <MatchRow
                key={index}
                match={match}
                open={open}
                value={targets[index] ?? ""}
                onChange={(value) =>
                  setTargets(targets.map((old, position) => (position === index ? value : old)))
                }
              />
            ))}
          </ul>
          <div className="narrow">
            <label htmlFor="label">Identificação (opcional)</label>
            <input
              id="label"
              value={label}
              onChange={(event) => setLabel(event.target.value)}
              maxLength={80}
              placeholder="Ex.: TikTok"
            />
            <label className="check">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(event) => setConfirmed(event.target.checked)}
              />
              Gerei estes links na minha conta do programa oficial e conferi os pares.
            </label>
            {repeated && (
              <p className="form-error" role="alert">
                Há um produto escolhido para mais de um link.
              </p>
            )}
            <button
              type="button"
              onClick={handleSave}
              disabled={pending || !confirmed || repeated || pairs.length === 0}
            >
              {pending ? "Gravando…" : `Gravar ${count(pairs.length, "link", "links")}`}
            </button>
          </div>
        </section>
      )}
      {message && (
        <p
          className={message.failed ? "form-error" : "ok"}
          role={message.failed ? "alert" : "status"}
        >
          {message.text}
        </p>
      )}
    </>
  );
}

type RowProps = {
  match: Match;
  open: Conversion[];
  value: string;
  onChange: (value: string) => void;
};

function MatchRow({ match, open, value, onChange }: RowProps) {
  return (
    <li>
      <div>
        <span className="break-all">{match.url}</span>
        {match.message && (
          <p className={match.kind === "refused" ? "fail" : "muted"}>{match.message}</p>
        )}
      </div>
      {match.kind !== "refused" && (
        <select
          aria-label={`Produto do link ${match.url}`}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        >
          <option value="">Não usar</option>
          {open.map((item) => (
            <option key={item.id} value={item.id}>
              {item.product.name}
            </option>
          ))}
        </select>
      )}
    </li>
  );
}
