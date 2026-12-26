import Link from "@/modules/shell/link";

import { PLATFORM_LABELS } from "@/modules/products/types";

import { daysAgo } from "./format";
import { type Options, SOURCE_LABELS } from "./types";

type Props = { path: string; params: Record<string, string>; options: Options; deleted?: boolean };

const PRESETS = [
  ["7 dias", 7],
  ["30 dias", 30],
  ["90 dias", 90],
] as const;

export function ResultFilters({ path, params, options, deleted }: Props) {
  const today = daysAgo(0);
  const others = Object.fromEntries(
    Object.entries(params).filter(([name]) => !["start", "end", "page"].includes(name)),
  );
  const presets = PRESETS.map(([label, days]) => ({
    label,
    period: { start: daysAgo(days - 1), end: today } as Record<string, string>,
  }));
  const selects = [
    {
      name: "product_id",
      label: "Produto",
      all: "Todos",
      items: options.products.map((item) => [item.id, item.name] as const),
    },
    {
      name: "video_id",
      label: "Vídeo",
      all: "Todos",
      items: options.videos.map((item) => [item.id, item.title] as const),
    },
    {
      name: "platform",
      label: "Loja do produto",
      all: "Todas",
      items: Object.entries(PLATFORM_LABELS),
    },
    {
      name: "source",
      label: "Origem dos números",
      all: "Todas",
      items: Object.entries(SOURCE_LABELS),
    },
  ];
  return (
    <>
      <nav className="presets" aria-label="Períodos prontos">
        {[{ label: "Todo o período", period: {} as Record<string, string> }, ...presets].map(
          ({ label, period }) => (
            <Link
              key={label}
              href={`${path}?${new URLSearchParams({ ...others, ...period })}`}
              aria-current={
                params.start === period.start && params.end === period.end ? "true" : undefined
              }
            >
              {label}
            </Link>
          ),
        )}
      </nav>
      <form className="filters" action={path} key={JSON.stringify(params)}>
        <div>
          <label htmlFor="start">De</label>
          <input id="start" name="start" type="date" defaultValue={params.start} max={today} />
        </div>
        <div>
          <label htmlFor="end">Até</label>
          <input id="end" name="end" type="date" defaultValue={params.end} max={today} />
        </div>
        {selects.map(({ name, label, all, items }) => (
          <div key={name}>
            <label htmlFor={name}>{label}</label>
            <select id={name} name={name} defaultValue={params[name] ?? ""}>
              <option value="">{all}</option>
              {items.map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </div>
        ))}
        {deleted && (
          <div>
            <label htmlFor="deleted">Mostrar</label>
            <select id="deleted" name="deleted" defaultValue={params.deleted ?? ""}>
              <option value="">Ativos</option>
              <option value="true">Excluídos</option>
            </select>
          </div>
        )}
        {params.import_id && <input type="hidden" name="import_id" value={params.import_id} />}
        <div className="filter-actions">
          <button type="submit">Filtrar</button>
          <Link href={path}>Limpar</Link>
        </div>
      </form>
    </>
  );
}
