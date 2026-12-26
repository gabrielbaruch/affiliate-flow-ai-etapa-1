import type { ReactNode } from "react";

import { apiGet } from "@/lib/api-server";
import { formatNumber, formatPrice } from "@/lib/format";
import { requireAdmin } from "@/modules/auth/session";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";

type Overview = {
  system: Record<
    | "products_imported"
    | "links_pending"
    | "products_without_commission"
    | "scripts"
    | "videos"
    | "videos_waiting"
    | "publications_failed"
    | "publications_uncertain",
    number
  >;
  platform: { published: number };
  informed: {
    links_valid: number;
    published: number;
    clicks: number | null;
    sales: number | null;
    commission: string | null;
  };
};

type Figure = [label: string, value: number | string | null, href: string];

function Group({ title, note, figures }: { title: string; note: ReactNode; figures: Figure[] }) {
  return (
    <section>
      <h2>{title}</h2>
      <p className="muted">{note}</p>
      <dl className="tiles">
        {figures.map(([label, value, href]) => (
          <div key={label}>
            <dt>
              <Link href={href}>{label}</Link>
            </dt>
            {value === null ? (
              <dd className="muted">Não informado</dd>
            ) : (
              <dd>{typeof value === "number" ? formatNumber(value) : value}</dd>
            )}
          </div>
        ))}
      </dl>
    </section>
  );
}

export default async function OverviewPage() {
  const admin = await requireAdmin();
  const { system, platform, informed } = await apiGet<Overview>("/overview");
  return (
    <AppShell admin={admin} current="/painel" title="Painel">
      <Group
        title="Contado pelo sistema"
        note="Números exatos do que existe aqui dentro."
        figures={[
          ["Produtos importados", system.products_imported, "/produtos/importar"],
          ["Produtos sem link de afiliado", system.links_pending, "/links/converter"],
          ["Produtos sem comissão informada", system.products_without_commission, "/produtos"],
          ["Roteiros produzidos", system.scripts, "/conteudos"],
          ["Vídeos gerados", system.videos, "/videos"],
          ["Vídeos aguardando publicação", system.videos_waiting, "/central"],
          ["Publicações com falha", system.publications_failed, "/central?situacao=falhas"],
          ["Resultados incertos", system.publications_uncertain, "/central?situacao=falhas"],
        ]}
      />
      <Group
        title="Confirmado pela plataforma"
        note="Resposta das redes às publicações feitas por aqui."
        figures={[["Publicações realizadas", platform.published, "/central"]]}
      />
      <Group
        title="Informado por você"
        note="O sistema não confere estes números nem os links nas lojas."
        figures={[
          ["Links de afiliado confirmados", informed.links_valid, "/links"],
          ["Publicações registradas à mão", informed.published, "/central"],
          ["Cliques", informed.clicks, "/resultados"],
          ["Vendas", informed.sales, "/resultados"],
          [
            "Comissões",
            informed.commission === null ? null : formatPrice(informed.commission),
            "/resultados",
          ],
        ]}
      />
      <section>
        <h2>Estimado</h2>
        <p className="muted">Nada. O sistema não faz estimativas.</p>
      </section>
    </AppShell>
  );
}
