"use client";

import { type ComponentProps, useSyncExternalStore } from "react";

const neverChanges = () => () => {};

/**
 * Botão de envio que só liga quando a tela já responde. Antes disso, o navegador enviaria o
 * formulário por conta própria e recarregaria a página, perdendo o que foi digitado.
 */
export function SubmitButton({ disabled, ...props }: Omit<ComponentProps<"button">, "type">) {
  const ready = useSyncExternalStore(
    neverChanges,
    () => true,
    () => false,
  );
  return <button {...props} type="submit" disabled={disabled || !ready} />;
}
