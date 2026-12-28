import Link from "@/modules/shell/link";
import type { ReactNode } from "react";

import { LogoutButton } from "@/modules/auth/logout-button";
import type { Admin } from "@/modules/auth/session";

const SECTIONS = [
  ["/painel", "Painel"],
  ["/produtos", "Produtos"],
  ["/conteudos", "Conteúdos"],
  ["/videos", "Vídeos"],
  ["/publicar", "Publicar vídeo"],
  ["/publicacoes", "Publicações"],
  ["/central", "Central"],
  ["/pagina", "Página pública"],
  ["/resultados", "Resultados"],
  ["/midia", "Mídia"],
  ["/links", "Links"],
  ["/conexoes", "Conexões"],
  ["/categorias", "Categorias"],
  ["/historico", "Histórico"],
  ["/seguranca", "Segurança"],
  ["/dashboard", "Serviços"],
] as const;

type Props = {
  admin: Admin;
  current: (typeof SECTIONS)[number][0];
  title: string;
  action?: ReactNode;
  children: ReactNode;
};

export function AppShell({ admin, current, title, action, children }: Props) {
  return (
    <>
      <header className="topbar">
        <span className="brand">Affiliate Flow AI</span>
        <nav aria-label="Principal">
          {SECTIONS.map(([href, label]) => (
            <Link key={href} href={href} aria-current={href === current ? "page" : undefined}>
              {label}
            </Link>
          ))}
        </nav>
        <span className="account">{admin.email}</span>
        <LogoutButton />
      </header>
      <main className="page">
        <div className="page-title">
          <h1>{title}</h1>
          {action}
        </div>
        {children}
      </main>
    </>
  );
}
