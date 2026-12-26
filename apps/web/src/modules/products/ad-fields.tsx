import { toInput } from "@/lib/format";

type Values = {
  description: string | null;
  seller: string | null;
  rating: string | null;
  image_url: string | null;
};

/** Dados do anúncio para consulta, iguais no cadastro e na importação. */
export function AdFields({ values }: { values?: Values }) {
  return (
    <>
      <label htmlFor="description">Descrição do anúncio</label>
      <textarea
        id="description"
        name="description"
        rows={4}
        maxLength={5000}
        defaultValue={values?.description ?? ""}
        aria-describedby="description-hint"
      />
      <p className="hint" id="description-hint">
        Só para consulta. Não entra nos textos gerados.
      </p>
      <div className="columns">
        <div>
          <label htmlFor="seller">Vendedor</label>
          <input id="seller" name="seller" maxLength={200} defaultValue={values?.seller ?? ""} />
        </div>
        <div>
          <label htmlFor="rating">Avaliação (0 a 5)</label>
          <input
            id="rating"
            name="rating"
            inputMode="decimal"
            defaultValue={toInput(values?.rating)}
          />
        </div>
      </div>
      <label htmlFor="image_url">Endereço da imagem do anúncio</label>
      <input
        id="image_url"
        name="image_url"
        type="url"
        maxLength={2048}
        placeholder="https://"
        defaultValue={values?.image_url ?? ""}
        aria-describedby="image-url-hint"
      />
      <p className="hint" id="image-url-hint">
        Só referência: a imagem não é baixada. Para usar, envie em Mídia com a licença.
      </p>
    </>
  );
}
