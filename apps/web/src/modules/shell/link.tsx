"use client";

import NextLink, { useLinkStatus } from "next/link";
import type { ComponentProps } from "react";

/** Barra no topo da tela enquanto a próxima página não chega. */
function Progress() {
  const { pending } = useLinkStatus();
  return pending ? <span className="progress" role="status" aria-label="Abrindo…" /> : null;
}

/**
 * Sem pré-carregamento: todas as telas são montadas na hora, então ele só multiplicaria
 * os pedidos ao servidor (um por item de menu e por linha de tabela).
 */
export default function Link({ children, ...props }: ComponentProps<typeof NextLink>) {
  return (
    <NextLink prefetch={false} {...props}>
      {children}
      <Progress />
    </NextLink>
  );
}
