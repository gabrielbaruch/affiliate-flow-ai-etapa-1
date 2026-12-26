"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";

type Props = {
  method: "POST" | "DELETE";
  path: string;
  label: string;
  /** Pergunta exibida antes de executar. */
  confirm?: string;
  redirectTo?: string;
  body?: object;
};

export function ActionButton({ method, path, label, confirm, redirectTo, body }: Props) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleClick() {
    if (confirm && !window.confirm(confirm)) return;
    setPending(true);
    setError(null);
    const result = await apiSend(method, path, body);
    setPending(false);
    if (!result.ok) return setError(result.message);
    if (redirectTo) router.push(redirectTo);
    router.refresh();
  }

  return (
    <>
      <button type="button" className="secondary" onClick={handleClick} disabled={pending}>
        {label}
      </button>
      {error && (
        <span className="form-error" role="alert">
          {error}
        </span>
      )}
    </>
  );
}
