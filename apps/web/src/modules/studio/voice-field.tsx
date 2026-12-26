"use client";

import { useId } from "react";

import type { VoiceStatus } from "./types";

type Props = {
  status: VoiceStatus;
  value: string | null;
  speed: number;
  onChange: (voice: string | null) => void;
  onSpeed: (speed: number) => void;
};

/** Voz sintética do próprio computador, com amostra para ouvir antes. */
export function VoiceField({ status, value, speed, onChange, onSpeed }: Props) {
  const id = useId();
  const voice = status.voices.find(({ key }) => key === value);
  return (
    <>
      <label htmlFor={id}>Voz do sistema</label>
      <select
        id={id}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value || null)}
        aria-describedby={`${id}-hint`}
      >
        <option value="">Sem voz</option>
        {status.voices.map(({ key, label }) => (
          <option key={key} value={key} disabled={!!status.unavailable_reason && key !== value}>
            {label}
          </option>
        ))}
      </select>
      <p className="hint" id={`${id}-hint`}>
        {voice?.description ?? "O vídeo sai sem narração."}
      </p>
      {status.unavailable_reason && <p className="notice">{status.unavailable_reason}</p>}
      {voice && (
        <>
          {!status.unavailable_reason && (
            <audio
              key={voice.key}
              src={`/api/v1/voices/${voice.key}/sample`}
              aria-label={`Amostra da voz ${voice.label}`}
              controls
              preload="none"
            />
          )}
          <label htmlFor={`${id}-speed`}>Velocidade da fala, %</label>
          <input
            id={`${id}-speed`}
            type="number"
            min={80}
            max={130}
            step={1}
            value={Number.isNaN(speed) ? "" : speed}
            onChange={(event) => onSpeed(event.target.valueAsNumber)}
            required
          />
        </>
      )}
    </>
  );
}
