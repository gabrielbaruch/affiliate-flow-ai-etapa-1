"use client";

import { useState } from "react";

import { formatPrice } from "@/lib/format";
import { PendingFields } from "@/modules/products/pending-fields";
import { PLATFORM_LABELS } from "@/modules/products/types";

import { type PreviewRow, ROW_STATUS, shortUrl } from "./types";

const STEP = 100;

export function PreviewTable({ rows }: { rows: PreviewRow[] }) {
  const [limit, setLimit] = useState(STEP);
  return (
    <>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th className="number">Linha</th>
              <th>Situação</th>
              <th>Endereço</th>
              <th>Plataforma</th>
              <th>Produto</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((row, index) => (
              <tr key={index}>
                <td className="number">{row.line}</td>
                <td className="break">
                  <strong className={row.status === "new" ? "ok" : "fail"}>
                    {ROW_STATUS[row.status]}
                  </strong>
                  {[...row.messages, ...row.warnings].map((message) => (
                    <div key={message}>{message}</div>
                  ))}
                </td>
                <td className="break">
                  {shortUrl(row.url)}
                  {row.external_id && <div className="muted">Código {row.external_id}</div>}
                  {row.status === "new" && !row.external_id && (
                    <div className="muted">Link de afiliado</div>
                  )}
                </td>
                <td>{row.platform ? PLATFORM_LABELS[row.platform] : ""}</td>
                <td className="break">
                  {row.product_name ?? row.values?.name}
                  {row.values?.price && !row.product_id && (
                    <div>{formatPrice(row.values.price)}</div>
                  )}
                  {row.status === "new" && !row.product_id && (
                    <div>
                      <PendingFields fields={row.pending} />
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit && (
        <button type="button" className="secondary" onClick={() => setLimit(limit + STEP)}>
          Mostrar mais ({rows.length - limit} restantes)
        </button>
      )}
    </>
  );
}
