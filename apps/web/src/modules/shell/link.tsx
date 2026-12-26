import NextLink from "next/link";
import type { ComponentProps } from "react";

/**
 * Sem pré-carregamento: todas as telas são montadas na hora, então ele só multiplicaria
 * os pedidos ao servidor (um por item de menu e por linha de tabela).
 */
export default function Link(props: ComponentProps<typeof NextLink>) {
  return <NextLink prefetch={false} {...props} />;
}
