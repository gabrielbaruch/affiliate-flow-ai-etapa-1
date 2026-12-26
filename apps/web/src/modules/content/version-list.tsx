import { formatDateTime } from "@/lib/format";
import { ActionButton } from "@/modules/shell/action-button";

import { TEXT_LABELS, type Version } from "./types";

type Props = { contentId: string; versions: Version[]; providers: Record<string, string> };

export function VersionList({ contentId, versions, providers }: Props) {
  const current = versions[0]?.number;
  return (
    <section aria-labelledby="versions-title">
      <h2 id="versions-title">Versões</h2>
      <ol className="history">
        {versions.map((version) => (
          <li key={version.number}>
            <div className="factor-head">
              <strong>
                Versão {version.number}
                {version.number === current && " (atual)"}
              </strong>
              <time dateTime={version.created_at}>{formatDateTime(version.created_at)}</time>
            </div>
            <p className="muted">
              {version.origin === "restored"
                ? `Restaurada da versão ${version.restored_from}`
                : version.origin === "generated"
                  ? `Gerada por ${providers[version.provider ?? ""] ?? version.provider}`
                  : "Escrita ou editada por você"}
              {version.claims_confirmed_at && ". Alertas confirmados por você"}
            </p>
            <details>
              <summary>Ver texto</summary>
              {(["title", "hook", "script", "cta", "caption"] as const).map(
                (name) =>
                  version[name] && (
                    <div key={name}>
                      <strong>{TEXT_LABELS[name]}</strong>
                      <p className="text">{version[name]}</p>
                    </div>
                  ),
              )}
              <p>{version.hashtags.join(" ")}</p>
            </details>
            {version.number !== current && (
              <ActionButton
                method="POST"
                path={`/contents/${contentId}/versions/${version.number}/restore`}
                body={{ base_version: current }}
                label={`Restaurar versão ${version.number}`}
                confirm="Restaurar este texto? Ele vira uma versão nova; edições não salvas serão perdidas."
              />
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
