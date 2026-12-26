"use client";

import { useId, useState } from "react";

import { formatSeconds } from "@/lib/format";
import { MediaPicker } from "@/modules/media/media-picker";
import { hasThumbnail, KIND_LABELS, type Media } from "@/modules/media/types";

import { MOVES, type Scene, TRANSITIONS } from "./types";

type Props = {
  number: number;
  count: number;
  scene: Scene;
  media: Media | undefined;
  /** Com a voz ligada, a fala define a duração. */
  voiced: boolean;
  onChange: (values: Partial<Scene>, media?: Media) => void;
  onMove: (step: -1 | 1) => void;
  onRemove: () => void;
};

export function SceneCard({ number, count, scene, media, voiced, ...actions }: Props) {
  const { onChange, onMove, onRemove } = actions;
  const id = useId();
  const [picking, setPicking] = useState(false);
  const numeric = (field: "seconds" | "clip_start" | "clip_volume") => ({
    id: `${id}-${field}`,
    type: "number",
    value: Number.isNaN(scene[field]) ? "" : scene[field],
    onChange: (event: { target: HTMLInputElement }) =>
      onChange({ [field]: event.target.valueAsNumber }),
    required: true,
  });

  return (
    <li className="scene">
      <div className="scene-head">
        <h3>Cena {number}</h3>
        <button
          type="button"
          className="secondary"
          onClick={() => onMove(-1)}
          disabled={number === 1}
          aria-label={`Subir cena ${number}`}
        >
          Subir
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => onMove(1)}
          disabled={number === count}
          aria-label={`Descer cena ${number}`}
        >
          Descer
        </button>
        <button
          type="button"
          className="secondary"
          onClick={onRemove}
          disabled={count === 1}
          aria-label={`Remover cena ${number}`}
        >
          Remover
        </button>
      </div>

      <div className="scene-media">
        {media && hasThumbnail(media) && (
          // eslint-disable-next-line @next/next/no-img-element -- exige o cookie de sessão
          <img src={`/api/v1/media/${media.id}/file?size=thumb`} alt="" />
        )}
        <span>
          {media ? `${KIND_LABELS[media.kind]}: ${media.title}` : "Sem mídia: fundo liso"}
          {media?.duration_ms != null && ` (${formatSeconds(media.duration_ms / 1000)})`}
        </span>
        <button type="button" className="secondary" onClick={() => setPicking(!picking)}>
          {media ? "Trocar" : "Escolher mídia"}
        </button>
        {media && (
          <button
            type="button"
            className="secondary"
            onClick={() => onChange({ media_id: null, clip_start: 0, clip_volume: 0 })}
          >
            Tirar
          </button>
        )}
      </div>
      {picking && (
        <MediaPicker
          kinds={["image", "video"]}
          onClose={() => setPicking(false)}
          onPick={(picked) => {
            onChange({ media_id: picked.id, clip_start: 0, clip_volume: 0 }, picked);
            setPicking(false);
          }}
        />
      )}

      <label htmlFor={`${id}-text`}>Texto na tela</label>
      <input
        id={`${id}-text`}
        value={scene.text}
        onChange={(event) => onChange({ text: event.target.value })}
        maxLength={120}
      />
      <label htmlFor={`${id}-caption`}>Legenda</label>
      <textarea
        id={`${id}-caption`}
        rows={2}
        value={scene.caption}
        onChange={(event) => onChange({ caption: event.target.value })}
        maxLength={400}
      />
      <div className="columns">
        <div>
          <label htmlFor={`${id}-seconds`}>Duração, em segundos</label>
          <input
            {...numeric("seconds")}
            min={1}
            max={30}
            step={0.1}
            readOnly={voiced && !!(scene.caption || scene.text)}
          />
        </div>
        {number > 1 && (
          <div>
            <label htmlFor={`${id}-transition`}>Entrada da cena</label>
            <select
              id={`${id}-transition`}
              value={scene.transition}
              onChange={(event) =>
                onChange({ transition: event.target.value as Scene["transition"] })
              }
            >
              {Object.entries(TRANSITIONS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        )}
        {media?.kind === "image" && scene.motion && (
          <div>
            <label htmlFor={`${id}-move`}>Movimento</label>
            <select
              id={`${id}-move`}
              value={scene.move}
              onChange={(event) => onChange({ move: event.target.value as Scene["move"] })}
            >
              {Object.entries(MOVES).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        )}
        {media && (
          <div>
            <label htmlFor={`${id}-fit`}>Enquadramento</label>
            <select
              id={`${id}-fit`}
              value={scene.fit}
              onChange={(event) => onChange({ fit: event.target.value as Scene["fit"] })}
            >
              <option value="cover">Preencher</option>
              <option value="contain">Inteira</option>
            </select>
          </div>
        )}
        {media?.kind === "video" && (
          <>
            <div>
              <label htmlFor={`${id}-clip_start`}>Começar em, segundos</label>
              <input {...numeric("clip_start")} min={0} max={36000} step={0.1} />
            </div>
            <div>
              <label htmlFor={`${id}-clip_volume`}>Som do vídeo, %</label>
              <input {...numeric("clip_volume")} min={0} max={100} step={1} />
            </div>
          </>
        )}
      </div>
      {media?.kind === "image" && (
        <label className="check">
          <input
            type="checkbox"
            checked={scene.motion}
            onChange={(event) => onChange({ motion: event.target.checked })}
          />
          Movimentar a imagem
        </label>
      )}
    </li>
  );
}
