import { apiGet } from "@/lib/api-server";
import { formatDateTime } from "@/lib/format";
import { requireAdmin } from "@/modules/auth/session";
import { CopyButton } from "@/modules/content/copy-button";
import { NETWORK_LABELS } from "@/modules/posts/types";
import { AutoRefresh } from "@/modules/publishing/auto-refresh";
import { ResolveForm } from "@/modules/publishing/resolve-form";
import {
  FAILURES,
  MODES,
  MOVING,
  PUBLICATION_STATUS,
  type PublicationDetail,
  statusText,
} from "@/modules/publishing/types";
import { ActionButton } from "@/modules/shell/action-button";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";

export default async function PublicationPage({ params }: { params: Promise<{ id: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).id);
  const item = await apiGet<PublicationDetail>(`/publications/${id}`);
  const failed = FAILURES.includes(item.status);
  const over = ["failed", "missed", "canceled"].includes(item.status);

  return (
    <AppShell
      admin={admin}
      current="/central"
      title={`${NETWORK_LABELS[item.network]}: ${item.title}`}
    >
      <AutoRefresh active={MOVING.includes(item.status) || item.status === "waiting"} />
      <div className="detail">
        <div>
          <section aria-labelledby="status-title">
            <h2 id="status-title">
              Situação: <span className={failed ? "fail" : undefined}>{statusText(item)}</span>
            </h2>
            {item.message && <p className="notice">{item.message}</p>}
            <p>
              {MODES[item.mode]}
              {item.account_name && `, conta ${item.account_name}`}.{" "}
              {item.status === "waiting" &&
                item.scheduled &&
                `Para ${formatDateTime(item.due_at)}.`}
            </p>
            {item.permalink && (
              <p className="break-all">
                <a href={item.permalink} target="_blank" rel="noopener noreferrer">
                  {item.permalink}
                </a>
              </p>
            )}
            {item.media_id && (
              <p className="muted break-all">Identificador na rede: {item.media_id}</p>
            )}
            <div className="row-actions">
              {item.can_cancel && (
                <ActionButton
                  method="POST"
                  path={`/publications/${id}/cancel`}
                  label="Cancelar"
                  confirm="Cancelar este envio?"
                />
              )}
              {item.can_check && (
                <ActionButton
                  method="POST"
                  path={`/publications/${id}/check`}
                  label="Consultar a rede agora"
                />
              )}
              {over && (
                <Link className="button" href={`/central/publicar/${item.post_id}`}>
                  Preparar novo envio
                </Link>
              )}
            </div>
          </section>
          {item.can_validate && (
            <section aria-labelledby="validate-title">
              <h2 id="validate-title">Esta conta funciona de verdade?</h2>
              <p>
                Abra a rede e veja se a publicação está no perfil e aparece para outras pessoas. Só
                então confirme: isso valida a conta e libera a opção de agendar.
              </p>
              <ActionButton
                method="POST"
                path={`/publications/${id}/validate`}
                label="Vi na rede e está certo"
                confirm="Confirmar que você viu esta publicação na rede?"
              />
            </section>
          )}
          {item.can_resolve && <ResolveForm id={item.id} />}
          <section aria-labelledby="steps-title">
            <h2 id="steps-title">Passos</h2>
            <ol className="history">
              {item.events.map((event, index) => (
                <li key={index}>
                  <div className="factor-head">
                    <strong>{PUBLICATION_STATUS[event.status]}</strong>
                    <time dateTime={event.created_at}>{formatDateTime(event.created_at)}</time>
                  </div>
                  {event.message && <p className="muted">{event.message}</p>}
                </li>
              ))}
            </ol>
          </section>
        </div>
        <section aria-labelledby="content-title">
          <h2 id="content-title">O que foi confirmado</h2>
          <p className="text">{item.text}</p>
          <CopyButton text={item.text} label="Copiar legenda" />
          <p className="break-all">
            Link de afiliado:{" "}
            <a href={item.link_url} target="_blank" rel="noopener noreferrer">
              {item.link_url}
            </a>
          </p>
          <p>
            Produto: <Link href={`/produtos/${item.product.id}`}>{item.product.name}</Link>.{" "}
            <Link href={`/publicacoes/${item.post_id}`}>Ver rascunho</Link>
          </p>
        </section>
      </div>
    </AppShell>
  );
}
