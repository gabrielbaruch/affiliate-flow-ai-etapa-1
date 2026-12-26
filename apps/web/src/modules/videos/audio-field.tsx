"use client";

import Link from "@/modules/shell/link";
import { useId, useState } from "react";

import { formatSeconds } from "@/lib/format";
import { MediaPicker } from "@/modules/media/media-picker";
import type { Media } from "@/modules/media/types";

type Props = {
  label: string;
  hint: string;
  media: Media | undefined;
  volume: number;
  needsProof?: boolean;
  onPick: (media: Media | null) => void;
  onVolume: (volume: number) => void;
};

export function AudioField({ label, hint, media, volume, needsProof, onPick, onVolume }: Props) {
  const id = useId();
  const [picking, setPicking] = useState(false);
  return (
    <fieldset>
      <legend>{label}</legend>
      <p className="hint">{hint}</p>
      <div className="scene-media">
        <span>
          {media ? media.title : "Nenhum áudio escolhido"}
          {media?.duration_ms != null && ` (${formatSeconds(media.duration_ms / 1000)})`}
        </span>
        <button type="button" className="secondary" onClick={() => setPicking(!picking)}>
          {media ? "Trocar" : "Escolher áudio"}
        </button>
        {media && (
          <button type="button" className="secondary" onClick={() => onPick(null)}>
            Tirar
          </button>
        )}
      </div>
      {media && needsProof && !media.license_proven && (
        <p className="form-error">
          Falta o comprovante da licença.{" "}
          <Link href={`/midia/${media.id}`}>Enviar comprovante</Link>
        </p>
      )}
      {picking && (
        <MediaPicker
          kinds={["audio"]}
          onClose={() => setPicking(false)}
          onPick={(picked) => {
            onPick(picked);
            setPicking(false);
          }}
        />
      )}
      {media && (
        <>
          <label htmlFor={id}>Volume: {volume}%</label>
          <input
            id={id}
            type="range"
            min={0}
            max={100}
            step={5}
            value={volume}
            onChange={(event) => onVolume(event.target.valueAsNumber)}
          />
        </>
      )}
    </fieldset>
  );
}
