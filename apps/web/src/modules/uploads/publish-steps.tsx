"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import { LinkSelect } from "@/modules/posts/post-fields";
import { type Network, NETWORK_LABELS } from "@/modules/posts/types";
import { ProductPicker } from "@/modules/products/product-picker";
import type { AffiliateLink } from "@/modules/products/types";
import Link from "@/modules/shell/link";

import { postStatus, type Upload, type UploadPost } from "./types";

type Step = "product" | "description" | "prepare";
type Props = {
  upload: Upload;
  /** Links do produto escolhido. Nulo quando o produto foi excluído. */
  links: AffiliateLink[] | null;
};

const ALL = Object.keys(NETWORK_LABELS) as Network[];

function PostRow({ post }: { post: UploadPost }) {
  const { publication } = post;
  const free = !publication || ["canceled", "failed", "missed"].includes(publication.status);
  const failed = publication && ["failed", "missed"].includes(publication.status);
  return (
    <li>
      <div>
        <strong>{NETWORK_LABELS[post.network]}</strong>: {postStatus(post)}
        {publication?.message && (
          <p className={failed ? "form-error" : "muted"}>{publication.message}</p>
        )}
        {publication?.permalink && (
          <p className="break-all">
            <a href={publication.permalink} target="_blank" rel="noopener noreferrer">
              {publication.permalink}
            </a>
          </p>
        )}
      </div>
      <div className="row-actions">
        {publication && <Link href={`/central/${publication.id}`}>Acompanhar</Link>}
        <Link href={`/publicacoes/${post.id}`}>
          {post.status === "approved" ? "Ver rascunho" : "Revisar e aprovar"}
        </Link>
        {post.status === "approved" && free && (
          <Link className="button" href={`/central/publicar/${post.id}`}>
            {failed ? "Tentar de novo" : "Publicar"}
          </Link>
        )}
      </div>
    </li>
  );
}

export function PublishSteps({ upload, links }: Props) {
  const router = useRouter();
  const drafted = upload.posts.map(({ network }) => network);
  const available = ALL.filter((network) => !drafted.includes(network));
  const [changing, setChanging] = useState(false);
  const [about, setAbout] = useState(upload.about);
  const [caption, setCaption] = useState(upload.caption);
  const [hashtags, setHashtags] = useState(upload.hashtags.join(" "));
  const [edited, setEdited] = useState(false);
  const [variant, setVariant] = useState(0);
  const [chosen, setChosen] = useState<Network[]>(ALL);
  const [linkId, setLinkId] = useState(links?.[0]?.id ?? "");
  const [busy, setBusy] = useState<Step | null>(null);
  const [error, setError] = useState<{ step: Step; text: string } | null>(null);
  const path = `/uploads/${upload.id}`;
  const networks = chosen.filter((network) => available.includes(network));
  const picking = !upload.product || links === null || changing;

  async function run<T>(step: Step, method: "PUT" | "POST", target: string, body: object) {
    setBusy(step);
    setError(null);
    const result = await apiSend<T>(method, target, body);
    setBusy(null);
    if (!result.ok) {
      setError({ step, text: result.message });
      return null;
    }
    return result.data;
  }

  async function pick(productId: string) {
    if (!(await run("product", "PUT", `${path}/product`, { product_id: productId }))) return;
    setChanging(false);
    router.refresh();
  }

  async function describe() {
    if (edited && !window.confirm("Trocar o texto que você editou por um novo?")) return;
    const written = await run<{ caption: string; hashtags: string[] }>(
      "description",
      "POST",
      `${path}/description`,
      { about, variant },
    );
    if (!written) return;
    setCaption(written.caption);
    setHashtags(written.hashtags.join(" "));
    setEdited(false);
    setVariant(variant + 1);
  }

  async function prepare() {
    const tags = hashtags.split(/[\s,]+/).filter(Boolean);
    const body = { networks, caption, hashtags: tags, link_id: linkId || null };
    const result = await run<Upload>("prepare", "POST", `${path}/posts`, body);
    if (!result) return;
    // Uma rede só: segue direto para a revisão dela.
    const [first, ...others] = result.posts;
    if (first && others.length === 0) return router.push(`/publicacoes/${first.id}`);
    router.refresh();
  }

  const problem = (step: Step) =>
    error?.step === step && (
      <p className="form-error" role="alert">
        {error.text}
      </p>
    );

  return (
    <div>
      <section aria-labelledby="product-title">
        <h2 id="product-title">2. Produto</h2>
        {upload.product && links !== null && (
          <p>
            <Link href={`/produtos/${upload.product.id}`}>{upload.product.name}</Link>{" "}
            {upload.posts.length === 0 && !changing && (
              <button type="button" className="secondary" onClick={() => setChanging(true)}>
                Trocar produto
              </button>
            )}
          </p>
        )}
        {upload.product && links === null && (
          <p className="notice">O produto “{upload.product.name}” foi excluído. Escolha outro.</p>
        )}
        {picking && (
          <>
            <ProductPicker
              label="Qual produto aparece no vídeo?"
              exclude={upload.product ? [upload.product.id] : []}
              onPick={({ id }) => void pick(id)}
            />
            <p className="hint">
              Não achou? <Link href="/produtos/novo">Cadastrar pelo link</Link>. O vídeo fica
              guardado esperando.
            </p>
          </>
        )}
        {problem("product")}
      </section>

      {upload.product && !picking && available.length > 0 && (
        <>
          <section className="block" aria-labelledby="description-title">
            <h2 id="description-title">3. Descrição</h2>
            <label htmlFor="about">O que aparece no vídeo? (opcional)</label>
            <input
              id="about"
              value={about}
              onChange={(event) => setAbout(event.target.value)}
              maxLength={300}
              placeholder="abro a caixa e mostro o tamanho na mão"
              aria-describedby="about-hint"
            />
            <p className="hint" id="about-hint">
              O sistema não assiste ao vídeo: ele escreve com os dados do produto e com o que você
              contar aqui.
            </p>
            <p>
              <button type="button" onClick={describe} disabled={busy !== null}>
                {busy === "description"
                  ? "Escrevendo…"
                  : caption
                    ? "Gerar outra descrição"
                    : "Gerar descrição"}
              </button>
            </p>
            {problem("description")}
            <label htmlFor="caption">Texto da publicação, para você ajustar</label>
            <textarea
              id="caption"
              rows={12}
              value={caption}
              onChange={(event) => {
                setCaption(event.target.value);
                setEdited(true);
              }}
              maxLength={4000}
            />
            <label htmlFor="hashtags">Hashtags, separadas por espaço</label>
            <textarea
              id="hashtags"
              rows={2}
              value={hashtags}
              onChange={(event) => {
                setHashtags(event.target.value);
                setEdited(true);
              }}
            />
          </section>

          <section className="block" aria-labelledby="prepare-title">
            <h2 id="prepare-title">4. Publicação</h2>
            <fieldset>
              <legend>Onde publicar</legend>
              {available.map((network) => (
                <label key={network} className="check">
                  <input
                    type="checkbox"
                    checked={chosen.includes(network)}
                    onChange={(event) =>
                      setChosen(
                        event.target.checked
                          ? [...chosen, network]
                          : chosen.filter((item) => item !== network),
                      )
                    }
                  />
                  {NETWORK_LABELS[network]}
                </label>
              ))}
            </fieldset>
            <LinkSelect links={links ?? []} value={linkId} onChange={setLinkId} />
            <p className="hint">
              {links?.length === 0 ? (
                <>
                  Este produto ainda não tem link de afiliado, e ele é necessário para aprovar.{" "}
                  <Link href={`/produtos/${upload.product.id}`}>Cadastrar link</Link>
                </>
              ) : (
                "Nas legendas o endereço não é clicável: use este link no seu perfil."
              )}
            </p>
            <button
              type="button"
              onClick={prepare}
              disabled={
                busy !== null || !upload.file_available || !caption.trim() || networks.length === 0
              }
            >
              {busy === "prepare" ? "Preparando…" : "Preparar publicação"}
            </button>
            <p className="hint">
              {upload.file_available
                ? "Cria um rascunho por rede para você revisar e aprovar. Nada é publicado agora."
                : "Este botão liga quando o vídeo estiver pronto."}
            </p>
            {problem("prepare")}
          </section>
        </>
      )}

      {upload.posts.length > 0 && (
        <section className="block" aria-labelledby="posts-title">
          <h2 id="posts-title">Andamento</h2>
          <ul className="rows">
            {upload.posts.map((post) => (
              <PostRow key={post.id} post={post} />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
