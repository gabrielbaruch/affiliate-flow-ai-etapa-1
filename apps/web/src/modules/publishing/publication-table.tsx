import { formatDateTime } from "@/lib/format";
import { NETWORK_LABELS } from "@/modules/posts/types";
import Link from "@/modules/shell/link";

import { FAILURES, type Publication, statusText } from "./types";

export function PublicationTable({ publications }: { publications: Publication[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Publicação</th>
            <th>Rede e conta</th>
            <th>Situação</th>
            <th>Data e horário</th>
            <th>Produto</th>
          </tr>
        </thead>
        <tbody>
          {publications.map((item) => (
            <tr key={item.id}>
              <td className="break">
                <Link href={`/central/${item.id}`}>{item.title}</Link>
              </td>
              <td>
                {NETWORK_LABELS[item.network]}
                {item.account_name && `, ${item.account_name}`}
              </td>
              <td>
                <span
                  className={
                    FAILURES.includes(item.status)
                      ? "fail"
                      : item.status === "published"
                        ? "ok"
                        : undefined
                  }
                >
                  {statusText(item)}
                </span>
              </td>
              <td>{formatDateTime(item.finished_at ?? item.due_at)}</td>
              <td>
                <Link href={`/produtos/${item.product.id}`}>{item.product.name}</Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
