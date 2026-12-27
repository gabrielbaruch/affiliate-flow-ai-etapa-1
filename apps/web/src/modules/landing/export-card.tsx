import type { Landing } from "./types";

/** Página pronta em um ZIP, para hospedar fora do computador. O envio é feito pela pessoa. */
export function ExportCard({ landing }: { landing: Landing }) {
  const ready = landing.items.some((item) => item.visible && item.problems.length === 0);
  return (
    <section aria-labelledby="export-title">
      <h2 id="export-title">Página na internet</h2>
      <p className="muted">
        Baixe a página pronta e envie o arquivo para a Cloudflare. Ela fica no ar mesmo com este
        computador desligado. Baixar não publica nada, e não é preciso usar
        “Publicar página” antes.
      </p>
      {ready ? (
        <p>
          <a className="button" href="/api/v1/landing/site" download>
            Baixar página
          </a>
        </p>
      ) : (
        <p className="notice">Adicione ao menos um produto visível, com link, antes de baixar.</p>
      )}
      <p className="hint">
        O que está na internet não muda sozinho. Depois de mudar um produto, um link ou um texto,
        baixe e envie de novo. Os preços somem 7 dias depois de conferidos.
      </p>
    </section>
  );
}
