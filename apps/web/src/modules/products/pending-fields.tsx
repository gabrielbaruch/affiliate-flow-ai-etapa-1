import { PRODUCT_FIELDS } from "./types";

type Props = { fields: string[] };

/** O que ninguém informou ainda. O sistema não preenche por conta própria. */
export function PendingFields({ fields }: Props) {
  if (fields.length === 0) return <span className="ok">Tudo preenchido</span>;
  return (
    <span className="muted">
      Pendente de preenchimento: {fields.map((field) => PRODUCT_FIELDS[field] ?? field).join(", ")}
    </span>
  );
}
