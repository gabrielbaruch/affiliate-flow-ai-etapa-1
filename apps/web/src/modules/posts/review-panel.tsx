"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { CopyButton } from "@/modules/content/copy-button";
import Link from "@/modules/shell/link";

import { exportUrl, POST_STATUS, type Post, type ReviewAction } from "./types";

export function ReviewPanel({ post, unsaved }: { post: Post; unsaved: boolean }) {
  const router = useRouter();
  const [note, setNote] = useState("");
  const [checked, setChecked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const incomplete = post.problems.length > 0;
  const open = post.status === "draft" || post.status === "changes_requested";

  async function act(action: ReviewAction) {
    setPending(true);
    setError(null);
    const result = await apiSend("POST", `/post-drafts/${post.id}/review`, {
      action,
      base_revision: post.revision,
      note: action === "request_changes" || action === "approve" ? note : "",
    });
    setPending(false);
    if (!result.ok) setError(result.message);
    router.refresh();
  }

  return (
    <div>
      <section aria-labelledby="review-title">
        <h2 id="review-title">Revisão: {POST_STATUS[post.status].toLowerCase()}</h2>
        {post.approved_at && (
          <p className="muted">
            Versão {post.revision} aprovada em {formatDateTime(post.approved_at)}.
          </p>
        )}
        {post.review_note && (
          <p className="notice text">
            <strong>Observação da revisão</strong>
            {`\n${post.review_note}`}
          </p>
        )}
        {incomplete && (
          <div className="notice">
            <strong>{open ? "Falta para enviar à revisão" : "Resolva antes de continuar"}</strong>
            <ul>
              {post.problems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          </div>
        )}
        {post.warnings.map((warning) => (
          <p key={warning} className="hint">
            {warning}
          </p>
        ))}
        {unsaved && <p className="muted">Salve o rascunho para continuar.</p>}

        {open && (
          <button
            type="button"
            onClick={() => act("submit")}
            disabled={pending || unsaved || incomplete}
          >
            Enviar para revisão
          </button>
        )}

        {post.status === "in_review" && (
          <>
            <label className="check">
              <input
                type="checkbox"
                checked={checked}
                onChange={(event) => setChecked(event.target.checked)}
              />
              Assisti ao vídeo inteiro, li o texto e conferi se o link abre o produto certo.
            </label>
            <label htmlFor="note">Observação, obrigatória ao pedir ajustes</label>
            <textarea
              id="note"
              rows={3}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              maxLength={1000}
            />
            <div className="row-actions">
              <button
                type="button"
                onClick={() => act("approve")}
                disabled={pending || unsaved || incomplete || !checked}
              >
                Aprovar
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => act("request_changes")}
                disabled={pending || unsaved || !note.trim()}
              >
                Pedir ajustes
              </button>
            </div>
          </>
        )}

        {post.status === "approved" && (
          <>
            <p className="hint">
              Baixe o pacote para publicar à mão, ou siga para a tela de publicação, que mostra a
              conta e pede a sua confirmação.
            </p>
            <div className="row-actions">
              {!incomplete && !unsaved && (
                <Link className="button" href={`/central/publicar/${post.id}`}>
                  Publicar
                </Link>
              )}
              {!incomplete && !unsaved && (
                <a className="button" href={exportUrl([post.id])}>
                  Baixar pacote (ZIP)
                </a>
              )}
              <button
                type="button"
                className="secondary"
                onClick={() => act("reopen")}
                disabled={pending || unsaved}
              >
                Reabrir para editar
              </button>
            </div>
          </>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
      </section>

      <section aria-labelledby="result-title">
        <h2 id="result-title">Como vai ficar</h2>
        {post.video_job?.file_available && (
          <video
            key={post.video_job.id}
            className="portrait"
            src={`/api/v1/video-jobs/${post.video_job.id}/file`}
            controls
            playsInline
            preload="metadata"
          />
        )}
        <p className="text">{post.text || "Sem legenda."}</p>
        {post.link && (
          <p className="break-all">
            Link de afiliado:{" "}
            <a href={post.link.url} target="_blank" rel="noopener noreferrer">
              {post.link.url}
            </a>
          </p>
        )}
        {post.status === "approved" && !incomplete && !unsaved && (
          <div className="row-actions">
            <CopyButton text={post.text} label="Copiar legenda" />
            <CopyButton text={post.link?.url ?? ""} label="Copiar link" />
          </div>
        )}
      </section>
    </div>
  );
}
