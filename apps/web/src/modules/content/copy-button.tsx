"use client";

import { useState } from "react";

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  async function handleClick() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
    setTimeout(() => setState("idle"), 2000);
  }

  return (
    <button type="button" className="secondary" onClick={handleClick} disabled={!text}>
      {state === "copied" ? "Copiado" : state === "failed" ? "Não foi possível copiar" : label}
    </button>
  );
}
