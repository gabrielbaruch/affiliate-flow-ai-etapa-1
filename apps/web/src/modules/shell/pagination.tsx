import Link from "@/modules/shell/link";

type Props = {
  path: string;
  params: Record<string, string>;
  page: number;
  pageSize: number;
  total: number;
};

export function Pagination({ path, params, page, pageSize, total }: Props) {
  const last = Math.max(Math.ceil(total / pageSize), 1);
  if (last === 1 && page === 1) return null;
  const href = (target: number) =>
    `${path}?${new URLSearchParams({ ...params, page: String(target) })}`;
  return (
    <nav className="pagination" aria-label="Páginas">
      {page > 1 && <Link href={href(Math.min(page - 1, last))}>Anterior</Link>}
      <span>
        Página {page} de {last}
      </span>
      {page < last && <Link href={href(page + 1)}>Próxima</Link>}
    </nav>
  );
}
