"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { ContentListItem } from "@/modules/content/types";
import type { AffiliateLink } from "@/modules/products/types";
import type { VideoJob } from "@/modules/videos/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import { LinkSelect, VideoSelect } from "./post-fields";
import { type Network, NETWORK_LABELS, type Post } from "./types";

/** Opções de texto que não são um conteúdo salvo. */
const READY = "pronta";
const BLANK = "";

type Props = {
  productId: string;
  contents: ContentListItem[];
  contentId?: string;
  jobs: VideoJob[];
  links: AffiliateLink[];
};

export function PostCreateForm({ productId, contents, contentId, jobs, links }: Props) {
  const router = useRouter();
  const [networks, setNetworks] = useState<Network[]>(["tiktok", "instagram"]);
  const [jobId, setJobId] = useState(jobs[0]?.id ?? "");
  const [linkId, setLinkId] = useState(links[0]?.id ?? "");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [repeated, setRepeated] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = String(form.get("content_id"));
    setPending(true);
    setError(null);
    const result = await apiSend<Post[]>("POST", "/post-drafts", {
      product_id: productId,
      networks,
      content_id: text === READY || text === BLANK ? null : text,
      write_caption: text === READY,
      allow_repeated: form.has("allow_repeated"),
      video_job_id: jobId || null,
      link_id: linkId || null,
    });
    if (!result.ok) {
      setPending(false);
      setRepeated((shown) => shown || !!result.fields?.includes("allow_repeated"));
      return setError(result.message);
    }
    const [first, ...others] = result.data;
    router.push(
      first && others.length === 0
        ? `/publicacoes/${first.id}`
        : `/publicacoes?product_id=${productId}`,
    );
  }

  return (
    <form method="post" onSubmit={handleSubmit}>
      <fieldset>
        <legend>Redes, um rascunho para cada</legend>
        {(Object.keys(NETWORK_LABELS) as Network[]).map((network) => (
          <label key={network} className="check">
            <input
              type="checkbox"
              checked={networks.includes(network)}
              onChange={(event) =>
                setNetworks(
                  event.target.checked
                    ? [...networks, network]
                    : networks.filter((item) => item !== network),
                )
              }
            />
            {NETWORK_LABELS[network]}
          </label>
        ))}
      </fieldset>
      <VideoSelect jobs={jobs} value={jobId} onChange={setJobId} />
      <label htmlFor="content_id">Legenda e hashtags</label>
      <select id="content_id" name="content_id" defaultValue={contentId ?? contents[0]?.id ?? READY}>
        {contents.map(({ id, title }) => (
          <option key={id} value={id}>
            {title}
          </option>
        ))}
        <option value={READY}>Legenda pronta, com os dados do produto</option>
        <option value={BLANK}>Escrever do zero no rascunho</option>
      </select>
      <LinkSelect links={links} value={linkId} onChange={setLinkId} />
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {repeated && (
        <label className="check">
          <input type="checkbox" name="allow_repeated" />
          Criar outro rascunho mesmo assim
        </label>
      )}
      <SubmitButton disabled={pending || networks.length === 0}>
        {pending ? "Criando…" : networks.length > 1 ? "Criar rascunhos" : "Criar rascunho"}
      </SubmitButton>
    </form>
  );
}
