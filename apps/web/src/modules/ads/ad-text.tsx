import { CopyButton } from "@/modules/content/copy-button";
import Link from "@/modules/shell/link";

import type { AdText } from "./types";

/** O texto pronto para revisar. Editar abre o conteúdo salvo, com as versões anteriores. */
export function AdTextView({ text }: { text: AdText }) {
  const caption = [text.caption, text.hashtags.join(" ")].filter(Boolean).join("\n\n");
  const body = text.kind === "commercial" ? text.script : caption;
  return (
    <>
      <div className="row-actions copy">
        <CopyButton
          text={body}
          label={text.kind === "commercial" ? "Copiar roteiro" : "Copiar descrição"}
        />
        <Link href={`/conteudos/${text.content_id}`}>Editar</Link>
      </div>
      <p className="text ad-text">{body}</p>
    </>
  );
}
