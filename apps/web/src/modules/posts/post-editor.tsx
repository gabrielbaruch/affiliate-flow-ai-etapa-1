"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { AffiliateLink } from "@/modules/products/types";
import type { VideoJob } from "@/modules/videos/types";
import { SubmitButton } from "@/modules/shell/submit-button";

import { LinkSelect, VideoSelect } from "./post-fields";
import { ReviewPanel } from "./review-panel";
import type { Post } from "./types";

type Props = { post: Post; jobs: VideoJob[]; links: AffiliateLink[] };

const toFields = (post: Post) => ({
  title: post.title,
  video_job_id: post.video_job?.id ?? "",
  link_id: post.link?.id ?? "",
  caption: post.caption,
  hashtags: post.hashtags.join(" "),
});

export function PostEditor({ post, jobs, links }: Props) {
  const router = useRouter();
  const [fields, setFields] = useState(() => toFields(post));
  const [confirmed, setConfirmed] = useState(false);
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [pending, setPending] = useState(false);

  const changed = JSON.stringify(fields) !== JSON.stringify(toFields(post));
  const unconfirmed = post.problems.some((problem) => problem.includes("alertas"));
  const tags = fields.hashtags.split(/[\s,]+/).filter(Boolean);
  const text = [fields.caption.trim(), tags.map((tag) => `#${tag.replace(/^#+/, "")}`).join(" ")]
    .filter(Boolean)
    .join("\n\n");

  useEffect(() => {
    if (!changed || pending) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed, pending]);

  function change(values: Partial<typeof fields>) {
    setFields((current) => ({ ...current, ...values }));
    setConfirmed(false);
    setMessage(null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setMessage(null);
    const result = await apiSend<Post>("PUT", `/post-drafts/${post.id}`, {
      base_revision: post.revision,
      title: fields.title,
      video_job_id: fields.video_job_id || null,
      link_id: fields.link_id || null,
      caption: fields.caption,
      hashtags: tags,
      claims_confirmed: confirmed,
    });
    setPending(false);
    if (!result.ok) {
      setNeedsConfirmation(result.message.includes("alertas"));
      return setMessage({ text: result.message, failed: true });
    }
    setFields(toFields(result.data));
    setNeedsConfirmation(false);
    setMessage({ text: "Rascunho salvo.", failed: false });
    router.refresh();
  }

  return (
    <div className="detail">
      <form method="post" onSubmit={handleSubmit}>
        {(post.status === "approved" || post.status === "in_review") && (
          <p className="notice">Se você mudar algo e salvar, será preciso revisar de novo.</p>
        )}
        <label htmlFor="title">Título interno</label>
        <input
          id="title"
          value={fields.title}
          onChange={(event) => change({ title: event.target.value })}
          minLength={2}
          maxLength={200}
          required
        />
        <VideoSelect
          jobs={jobs}
          current={post.video_job}
          value={fields.video_job_id}
          onChange={(video_job_id) => change({ video_job_id })}
        />
        <LinkSelect
          links={links}
          current={post.link}
          value={fields.link_id}
          onChange={(link_id) => change({ link_id })}
        />
        <label htmlFor="caption">Legenda</label>
        <textarea
          id="caption"
          rows={8}
          value={fields.caption}
          onChange={(event) => change({ caption: event.target.value })}
          maxLength={4000}
        />
        <label htmlFor="hashtags">Hashtags, separadas por espaço</label>
        <textarea
          id="hashtags"
          rows={2}
          value={fields.hashtags}
          onChange={(event) => change({ hashtags: event.target.value })}
          aria-describedby="length"
        />
        <p className={text.length > post.max_text ? "form-error" : "hint"} id="length">
          {text.length} de {post.max_text} caracteres, com as hashtags.
        </p>
        {(post.issues.length > 0 || needsConfirmation) && (
          <div className="notice">
            <strong>Trechos para revisar</strong>
            {needsConfirmation ? (
              <p>Corrija os trechos citados abaixo, ou mantenha só o que puder comprovar.</p>
            ) : (
              <ul>
                {post.issues.map((issue, index) => (
                  <li key={index}>
                    {issue.excerpt && `“${issue.excerpt}”: `}
                    {issue.message}
                  </li>
                ))}
              </ul>
            )}
            <label className="check">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(event) => setConfirmed(event.target.checked)}
              />
              Revisei: o que escrevi é verdade e posso comprovar.
            </label>
          </div>
        )}
        {message && (
          <p
            className={message.failed ? "form-error" : "ok"}
            role={message.failed ? "alert" : "status"}
          >
            {message.text}
          </p>
        )}
        <SubmitButton disabled={pending || !(changed || (unconfirmed && confirmed))}>
          {pending ? "Salvando…" : "Salvar rascunho"}
        </SubmitButton>
      </form>
      <ReviewPanel key={`${post.revision}-${post.status}`} post={post} unsaved={changed} />
    </div>
  );
}
