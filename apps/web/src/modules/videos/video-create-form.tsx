"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { ContentListItem } from "@/modules/content/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import type { Video, VideoTemplate } from "./types";

type Props = {
  productId: string;
  contents: ContentListItem[];
  contentId?: string;
  templates: VideoTemplate[];
};

export function VideoCreateForm({ productId, contents, contentId, templates }: Props) {
  const router = useRouter();
  const [template, setTemplate] = useState(templates[0]?.key ?? "");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError(null);
    const result = await apiSend<Video>("POST", "/videos", {
      product_id: productId,
      content_id: form.get("content_id") || null,
      template,
    });
    if (!result.ok) {
      setPending(false);
      return setError(result.message);
    }
    router.push(`/videos/${result.data.id}`);
  }

  return (
    <form method="post" onSubmit={handleSubmit}>
      <label htmlFor="content_id">Textos do vídeo</label>
      <select id="content_id" name="content_id" defaultValue={contentId ?? contents[0]?.id ?? ""}>
        {contents.map(({ id, title }) => (
          <option key={id} value={id}>
            {title}
          </option>
        ))}
        <option value="">Sem conteúdo salvo: escrever no editor</option>
      </select>
      <label htmlFor="template">Modelo vertical (9:16)</label>
      <select
        id="template"
        value={template}
        onChange={(event) => setTemplate(event.target.value)}
        aria-describedby="new-template-hint"
      >
        {templates.map(({ key, label }) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
      <p className="hint" id="new-template-hint">
        {templates.find(({ key }) => key === template)?.description}
      </p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <SubmitButton disabled={pending}>
        {pending ? "Montando…" : "Montar com mídia local"}
      </SubmitButton>
    </form>
  );
}
