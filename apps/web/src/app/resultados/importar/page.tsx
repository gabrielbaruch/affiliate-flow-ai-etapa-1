import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { ImportForm } from "@/modules/analytics/import-form";
import { ImportList } from "@/modules/analytics/import-list";
import type { ImportRecord } from "@/modules/analytics/types";
import { requireAdmin } from "@/modules/auth/session";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

export default async function ImportPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["page"]);
  const imports = await apiGet<Page<ImportRecord>>(
    `/analytics/imports?${new URLSearchParams(params)}`,
  );
  return (
    <AppShell
      admin={admin}
      current="/resultados"
      title="Importar resultados"
      action={<Link href="/resultados">Voltar ao resumo</Link>}
    >
      <p>
        Preencha o <a href="/api/v1/analytics/template">modelo de planilha</a> e salve como CSV, com
        uma linha por dia. São obrigatórias as colunas data e origem e pelo menos um número.
      </p>
      <p className="muted">
        Use o número de cada dia, não o acumulado. Deixe em branco o que não souber. Produto e vídeo
        precisam ter o mesmo nome do cadastro, ou o código que aparece no CSV exportado.
      </p>
      <ImportForm />
      <section className="block" aria-labelledby="imports-title">
        <h2 id="imports-title">Importações anteriores</h2>
        <ImportList imports={imports.items} />
        <Pagination
          path="/resultados/importar"
          params={params}
          page={imports.page}
          pageSize={imports.page_size}
          total={imports.total}
        />
      </section>
    </AppShell>
  );
}
