import { apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import { type ChangeEvent, HistoryList } from "@/modules/history/history-list";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";

export default async function HistoryPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["product_id", "page"]);
  const result = await apiList<Page<ChangeEvent>>("/history", new URLSearchParams(params));
  return (
    <AppShell admin={admin} current="/historico" title="Histórico de alterações">
      <HistoryList events={result?.items ?? []} showEntity />
      {result && (
        <Pagination
          path="/historico"
          params={params}
          page={result.page}
          pageSize={result.page_size}
          total={result.total}
        />
      )}
    </AppShell>
  );
}
