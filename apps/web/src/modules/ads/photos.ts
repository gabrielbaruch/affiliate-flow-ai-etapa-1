import { apiSend } from "@/lib/api-client";
import type { MediaDetail } from "@/modules/media/types";

const MAX_BYTES = 50 * 1024 * 1024;

/** De quem é a imagem define a origem e a licença gravadas na biblioteca. */
export const RIGHTS = {
  own: { label: "São minhas", origin: "own", license: "own_rights" },
  program: {
    label: "São do programa de afiliados, que permite o uso",
    origin: "platform_affiliate_material",
    license: "affiliate_program_terms",
  },
  seller: {
    label: "O vendedor me autorizou por escrito",
    origin: "seller",
    license: "written_permission",
  },
} as const;
export type Right = keyof typeof RIGHTS;

/** Envia uma por vez. Devolve as que falharam, para tentar só elas de novo. */
export async function sendPhotos(
  productId: string,
  files: File[],
  right: Right,
  onProgress: (text: string) => void,
): Promise<{ failed: File[]; reason: string }> {
  const failed: File[] = [];
  let reason = "";
  for (const [index, file] of files.entries()) {
    onProgress(`Enviando foto ${index + 1} de ${files.length}…`);
    if (file.size > MAX_BYTES) {
      failed.push(file);
      reason = `${file.name} passa de 50 MB.`;
      continue;
    }
    const form = new FormData();
    form.set("file", file);
    // O nome do arquivo identifica a foto na biblioteca; a API exige ao menos duas letras.
    form.set("title", `Foto ${file.name}`.slice(0, 200));
    form.set("origin", RIGHTS[right].origin);
    form.set("license", RIGHTS[right].license);
    form.set("rights_confirmed", "true");
    form.append("product_ids", productId);
    const result = await apiSend<MediaDetail>("POST", "/media", form);
    if (!result.ok) {
      failed.push(file);
      reason = `${file.name}: ${result.message}`;
    }
  }
  return { failed, reason };
}
