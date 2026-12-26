import { formatDateTime } from "@/lib/format";
import Link from "@/modules/shell/link";

import type { Conversion } from "./types";

export function ConversionHistory({ conversions }: { conversions: Conversion[] }) {
  if (conversions.length === 0) return <p className="muted">Nenhum link convertido ainda.</p>;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Produto</th>
            <th>Endereço original</th>
            <th>Link convertido</th>
            <th>Concluído em</th>
          </tr>
        </thead>
        <tbody>
          {conversions.map((item) => (
            <tr key={item.id}>
              <td className="break">
                <Link href={`/produtos/${item.product.id}`}>{item.product.name}</Link>
              </td>
              <td className="break">{item.original_url}</td>
              <td className="break">{item.converted_url}</td>
              <td>{item.closed_at && formatDateTime(item.closed_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
