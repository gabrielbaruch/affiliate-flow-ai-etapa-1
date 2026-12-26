"use client";

import type { Creator } from "./types";

export type DirectOptions = {
  privacy_level: string;
  allow_comment: boolean;
  allow_duet: boolean;
  allow_stitch: boolean;
  own_brand: boolean;
  branded: boolean;
};

export const NO_OPTIONS: DirectOptions = {
  privacy_level: "",
  allow_comment: false,
  allow_duet: false,
  allow_stitch: false,
  own_brand: false,
  branded: false,
};

type Props = {
  creator: Creator;
  value: DirectOptions;
  commercial: boolean;
  onChange: (value: DirectOptions) => void;
  onCommercial: (on: boolean) => void;
};

/** Escolhas que a TikTok exige na publicação direta. Nada vem marcado. */
export function TikTokOptions({ creator, value, commercial, onChange, onCommercial }: Props) {
  const toggle = (name: keyof DirectOptions, label: string, allowed = true) => (
    <label className="check">
      <input
        type="checkbox"
        checked={Boolean(value[name])}
        disabled={!allowed}
        onChange={(event) => onChange({ ...value, [name]: event.target.checked })}
      />
      {label}
      {!allowed && " (desligado na sua conta)"}
    </label>
  );
  return (
    <fieldset>
      <legend>Opções do TikTok para {creator.name}</legend>
      <label htmlFor="privacy">Quem pode ver</label>
      <select
        id="privacy"
        value={value.privacy_level}
        onChange={(event) => onChange({ ...value, privacy_level: event.target.value })}
        required
      >
        <option value="">Escolha</option>
        {Object.entries(creator.privacy_levels).map(([level, label]) => (
          <option key={level} value={level} disabled={level === "SELF_ONLY" && value.branded}>
            {label}
          </option>
        ))}
      </select>
      {toggle("allow_comment", "Permitir comentários", creator.comment_allowed)}
      {toggle("allow_duet", "Permitir dueto", creator.duet_allowed)}
      {toggle("allow_stitch", "Permitir costura (stitch)", creator.stitch_allowed)}
      <label className="check">
        <input
          type="checkbox"
          checked={commercial}
          onChange={(event) => {
            onCommercial(event.target.checked);
            onChange({ ...value, own_brand: false, branded: false });
          }}
        />
        Este conteúdo promove uma marca, um produto ou um serviço
      </label>
      {commercial && (
        <>
          {toggle("own_brand", "Sua marca: você promove o seu próprio negócio")}
          {toggle("branded", "Conteúdo de marca: você promove outro negócio, como em afiliados")}
        </>
      )}
      <p className="hint">
        Ao publicar, você concorda com{" "}
        {value.branded && (
          <>
            a{" "}
            <a
              href="https://www.tiktok.com/legal/page/global/bc-policy/en"
              target="_blank"
              rel="noopener noreferrer"
            >
              Política de Conteúdo de Marca
            </a>{" "}
            e com{" "}
          </>
        )}
        a{" "}
        <a
          href="https://www.tiktok.com/legal/page/global/music-usage-confirmation/en"
          target="_blank"
          rel="noopener noreferrer"
        >
          Confirmação de Uso de Música
        </a>{" "}
        do TikTok. O vídeo pode levar alguns minutos para aparecer no perfil.
      </p>
    </fieldset>
  );
}
