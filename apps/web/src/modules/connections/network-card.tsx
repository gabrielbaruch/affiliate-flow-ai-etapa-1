"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateOnly, formatDateTime } from "@/lib/format";

import { type Connection, type Network, STATES } from "./types";

type Message = { text: string; failed: boolean };

export function NetworkCard({ network }: { network: Network }) {
  const router = useRouter();
  const [portfolio, setPortfolio] = useState(false);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  const attempt = network.last_attempt;
  const off = network.unavailable_reason !== null;

  async function connect() {
    setPending(true);
    setMessage(null);
    const result = await apiSend<{ url: string }>("POST", `/connections/${network.key}/start`, {
      portfolio,
    });
    if (!result.ok) {
      setPending(false);
      return setMessage({ text: result.message, failed: true });
    }
    window.location.assign(result.data.url);
  }

  async function check(connection: Connection) {
    setPending(true);
    setMessage(null);
    const result = await apiSend<Connection>("POST", `/connections/${connection.id}/check`);
    setPending(false);
    setMessage(
      result.ok
        ? {
            text: `${result.data.name}: ${STATES[result.data.state].toLowerCase()}.`,
            failed: result.data.state !== "connected" && result.data.state !== "expiring",
          }
        : { text: result.message, failed: true },
    );
    router.refresh();
  }

  async function disconnect(connection: Connection) {
    if (!window.confirm(`Desconectar ${connection.name}? O acesso guardado será apagado.`)) return;
    setPending(true);
    setMessage(null);
    const result = await apiSend<{ message: string }>("DELETE", `/connections/${connection.id}`);
    setPending(false);
    setMessage({ text: result.ok ? result.data.message : result.message, failed: !result.ok });
    router.refresh();
  }

  return (
    <section aria-labelledby={`${network.key}-title`}>
      <h2 id={`${network.key}-title`}>{network.label}</h2>
      {off && <p className="notice">Desligado. {network.unavailable_reason}</p>}
      {!off && !network.validated && (
        <p className="notice">
          Não validado: esta conexão foi testada só com uma rede simulada. O primeiro login real é o
          teste.
        </p>
      )}
      {network.connections.length === 0 && <p className="muted">Nenhuma conta conectada.</p>}
      <ul className="rows">
        {network.connections.map((connection) => {
          const good = connection.state === "connected";
          return (
            <li key={connection.id}>
              <div>
                <strong>{connection.name}</strong>{" "}
                <span className={good ? "ok" : "fail"}>{STATES[connection.state]}</span>
                <p className="muted">
                  Conferida em {formatDateTime(connection.checked_at)}.{" "}
                  {connection.expires_at
                    ? `Conecte de novo até ${formatDateOnly(connection.expires_at)}.`
                    : connection.state !== "revoked" && "A rede não informou prazo."}
                </p>
                {connection.missing_permissions.length > 0 && connection.state !== "revoked" && (
                  <p className="form-error">
                    Falta permitir: {connection.missing_permissions.join("; ")}. Desconecte e conecte
                    de novo, aceitando tudo.
                  </p>
                )}
                <div className="row-actions">
                  {connection.state !== "revoked" && (
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => check(connection)}
                      disabled={pending}
                      aria-label={`Verificar ${connection.name}`}
                    >
                      Verificar agora
                    </button>
                  )}
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => disconnect(connection)}
                    disabled={pending}
                    aria-label={`Desconectar ${connection.name}`}
                  >
                    Desconectar
                  </button>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
      {(attempt?.status === "failed" || attempt?.status === "cancelled") && attempt.message && (
        <p className={attempt.status === "failed" ? "form-error" : "muted"}>
          Última tentativa, em {formatDateTime(attempt.created_at)}: {attempt.message}
        </p>
      )}
      {network.key === "instagram" && !off && (
        <label className="check">
          <input
            type="checkbox"
            checked={portfolio}
            onChange={(event) => setPortfolio(event.target.checked)}
          />
          Minha Página do Facebook está em um portfólio empresarial (pede uma permissão a mais)
        </label>
      )}
      {message && (
        <p
          className={message.failed ? "form-error" : "ok"}
          role={message.failed ? "alert" : "status"}
        >
          {message.text}
        </p>
      )}
      <button type="button" onClick={connect} disabled={pending || off}>
        {network.connections.length ? "Conectar outra ou renovar" : `Conectar ${network.label}`}
      </button>
      <details>
        <summary>O que será pedido e como cadastrar</summary>
        <p>Permissões pedidas no site oficial da rede:</p>
        <ul>
          {network.permissions.map((permission) => (
            <li key={permission}>{permission}</li>
          ))}
        </ul>
        <p>Endereço de retorno, para cadastrar no aplicativo da rede exatamente assim:</p>
        <p className="break">
          <code>{network.redirect_uri}</code>
        </p>
      </details>
    </section>
  );
}
