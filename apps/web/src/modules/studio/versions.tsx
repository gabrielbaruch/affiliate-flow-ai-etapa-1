"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import Link from "@/modules/shell/link";
import type { Video } from "@/modules/videos/types";

/** Versões do mesmo vídeo, para comparar ganchos. */
export function Versions({ video }: { video: Video }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function add() {
    setPending(true);
    setError(null);
    const result = await apiSend<Video>("POST", `/videos/${video.id}/versions`);
    setPending(false);
    if (!result.ok) return setError(result.message);
    router.push(`/videos/${result.data.id}`);
  }

  return (
    <div className="scene-media">
      {video.version_label && <strong>Versão de teste {video.version_label}</strong>}
      {video.versions.map(({ id, title, version_label }) => (
        <Link key={id} href={`/videos/${id}`} title={title}>
          Abrir versão {version_label}
        </Link>
      ))}
      <button type="button" className="secondary" onClick={add} disabled={pending}>
        {pending ? "Criando…" : "Criar versão com outro gancho"}
      </button>
      {error && (
        <span className="form-error" role="alert">
          {error}
        </span>
      )}
    </div>
  );
}
