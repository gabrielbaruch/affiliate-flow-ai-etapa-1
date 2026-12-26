import Link from "@/modules/shell/link";

import type { Category } from "@/modules/categories/types";

import { PLATFORM_LABELS } from "./types";

const SORTS = {
  recent: "Mais recentes",
  score: "Maior pontuação",
  commission: "Maior comissão",
  price_asc: "Menor preço",
  price_desc: "Maior preço",
  name: "Nome",
};

type Props = { params: Record<string, string>; categories: Category[] };

export function ProductFilters({ params, categories }: Props) {
  return (
    // A chave recria os campos quando os filtros mudam pela navegação.
    <form className="filters" action="/produtos" key={JSON.stringify(params)}>
      <div className="wide">
        <label htmlFor="q">Pesquisar</label>
        <input id="q" name="q" type="search" defaultValue={params.q} maxLength={200} />
      </div>
      <div>
        <label htmlFor="platform">Plataforma</label>
        <select id="platform" name="platform" defaultValue={params.platform ?? ""}>
          <option value="">Todas</option>
          {Object.entries(PLATFORM_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="category_id">Categoria</label>
        <select id="category_id" name="category_id" defaultValue={params.category_id ?? ""}>
          <option value="">Todas</option>
          {categories.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="min_price">Preço mínimo</label>
        <input id="min_price" name="min_price" inputMode="decimal" defaultValue={params.min_price} />
      </div>
      <div>
        <label htmlFor="max_price">Preço máximo</label>
        <input id="max_price" name="max_price" inputMode="decimal" defaultValue={params.max_price} />
      </div>
      <div>
        <label htmlFor="min_commission">Comissão mínima (%)</label>
        <input
          id="min_commission"
          name="min_commission"
          inputMode="decimal"
          defaultValue={params.min_commission}
        />
      </div>
      <div>
        <label htmlFor="has_link">Link de afiliado</label>
        <select id="has_link" name="has_link" defaultValue={params.has_link ?? ""}>
          <option value="">Todos</option>
          <option value="true">Com link</option>
          <option value="false">Sem link</option>
        </select>
      </div>
      <div>
        <label htmlFor="deleted">Situação</label>
        <select id="deleted" name="deleted" defaultValue={params.deleted ?? ""}>
          <option value="">Ativos</option>
          <option value="true">Excluídos</option>
        </select>
      </div>
      <div>
        <label htmlFor="sort">Ordenar por</label>
        <select id="sort" name="sort" defaultValue={params.sort ?? "recent"}>
          {Object.entries(SORTS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <div className="filter-actions">
        <button type="submit">Filtrar</button>
        <Link href="/produtos">Limpar</Link>
      </div>
    </form>
  );
}
