import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import { CopyButton } from "@/modules/content/copy-button";
import { NETWORK_LABELS, type Post } from "@/modules/posts/types";
import type { Page } from "@/modules/products/types";
import { ManualForm } from "@/modules/publishing/manual-form";
import { PublicationTable } from "@/modules/publishing/publication-table";
import { PublishForm } from "@/modules/publishing/publish-form";
import type { Central, Publication } from "@/modules/publishing/types";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";

const RELEASED = ["failed", "missed", "canceled"];

export default async function PublishPage({ params }: { params: Promise<{ postId: string }> }) {
  const admin = await requireAdmin();
  const id = encodeURIComponent((await params).postId);
  const [post, central, previous] = await Promise.all([
    apiGet<Post>(`/post-drafts/${id}`),
    apiGet<Central>("/publications/central"),
    apiGet<Page<Publication>>(`/publications?post_id=${id}`),
  ]);
  const setting = central.networks.find(({ network }) => network === post.network)!;
  const held = previous.items.some(({ status }) => !RELEASED.includes(status));
  const problems = post.deleted_at
    ? ["O rascunho foi excluído."]
    : post.status !== "approved"
      ? ["O rascunho ainda não foi aprovado."]
      : post.problems;

  return (
    <AppShell
      admin={admin}
      current="/central"
      title={`Publicar no ${NETWORK_LABELS[post.network]}: ${post.title}`}
    >
      <p>
        Produto: <Link href={`/produtos/${post.product.id}`}>{post.product.name}</Link>.{" "}
        <Link href={`/publicacoes/${post.id}`}>Editar o rascunho</Link>
      </p>
      {previous.items.length > 0 && (
        <>
          <h2>Envios deste rascunho</h2>
          <PublicationTable publications={previous.items} />
        </>
      )}
      <div className="detail">
        <div>
          {held ? (
            <p className="notice">
              Este rascunho já tem um envio em andamento ou concluído, por isso não pode ser enviado
              de novo.
            </p>
          ) : problems.length > 0 ? (
            <div className="notice">
              <strong>Resolva antes de publicar</strong>
              <ul>
                {problems.map((problem) => (
                  <li key={problem}>{problem}</li>
                ))}
              </ul>
            </div>
          ) : (
            <>
              <h2>Confirmar envio</h2>
              <PublishForm post={post} setting={setting} />
              <ManualForm post={post} />
            </>
          )}
        </div>
        <section aria-labelledby="content-title">
          <h2 id="content-title">O que será enviado</h2>
          {post.video_job?.file_available && (
            <video
              className="portrait"
              src={`/api/v1/video-jobs/${post.video_job.id}/file`}
              controls
              playsInline
              preload="metadata"
            />
          )}
          <h3>Legenda e hashtags</h3>
          <p className="text">{post.text || "Sem legenda."}</p>
          <CopyButton text={post.text} label="Copiar legenda" />
          {post.link && (
            <>
              <h3>Link de afiliado</h3>
              <p className="break-all">
                <a href={post.link.url} target="_blank" rel="noopener noreferrer">
                  {post.link.url}
                </a>
              </p>
              <p className="hint">
                O link não vai no vídeo. Deixe-o no perfil da rede ou na página de ofertas.
              </p>
            </>
          )}
        </section>
      </div>
    </AppShell>
  );
}
