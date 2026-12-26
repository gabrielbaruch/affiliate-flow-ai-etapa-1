import Link from "@/modules/shell/link";

import { apiList } from "@/lib/api-server";
import { pickParams, type SearchParams } from "@/lib/search-params";
import { requireAdmin } from "@/modules/auth/session";
import type { Page } from "@/modules/products/types";
import { AppShell } from "@/modules/shell/app-shell";
import { Pagination } from "@/modules/shell/pagination";
import { JobList } from "@/modules/videos/job-list";
import { JOB_STATUS, type VideoJob } from "@/modules/videos/types";

export default async function VideoJobsPage({ searchParams }: { searchParams: SearchParams }) {
  const admin = await requireAdmin();
  const params = await pickParams(searchParams, ["status", "page"]);
  const query = new URLSearchParams(params).toString();
  const result = await apiList<Page<VideoJob>>("/video-jobs", new URLSearchParams(params));

  return (
    <AppShell
      admin={admin}
      current="/videos"
      title="Tarefas de vídeo"
      action={<Link href="/videos">Voltar aos vídeos</Link>}
    >
      <form className="filters" action="/videos/tarefas" key={query}>
        <div>
          <label htmlFor="status">Situação</label>
          <select id="status" name="status" defaultValue={params.status ?? ""}>
            <option value="">Todas</option>
            {Object.entries(JOB_STATUS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="filter-actions">
          <button type="submit">Filtrar</button>
        </div>
      </form>
      {result === null ? (
        <p className="form-error" role="alert">
          Algum filtro tem valor inválido.
        </p>
      ) : (
        <>
          <JobList key={query} query={query} initialJobs={result.items} />
          <Pagination
            path="/videos/tarefas"
            params={params}
            page={result.page}
            pageSize={result.page_size}
            total={result.total}
          />
        </>
      )}
    </AppShell>
  );
}
