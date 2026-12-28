"use client";

import { useId } from "react";

import { type Right, RIGHTS } from "./photos";

type Props = {
  files: File[];
  right: Right | "";
  onFiles: (files: File[]) => void;
  onRight: (right: Right) => void;
};

/** Escolha das fotos e, só depois dela, de quem elas são. */
export function PhotoFields({ files, right, onFiles, onRight }: Props) {
  const id = useId();
  return (
    <>
      <label htmlFor={id}>Fotos ou vídeos do produto (opcional)</label>
      <input
        id={id}
        type="file"
        multiple
        accept="image/*,video/mp4,video/quicktime,video/webm,.heic,.heif"
        onChange={(event) => onFiles([...(event.target.files ?? [])])}
      />
      {files.length > 0 && (
        <fieldset>
          <legend>
            {files.length === 1 ? "Posso usar este arquivo" : `Posso usar os ${files.length} arquivos`}{" "}
            porque
          </legend>
          {Object.entries(RIGHTS).map(([key, { label }]) => (
            <label key={key} className="check">
              <input
                type="radio"
                name={`${id}-right`}
                checked={right === key}
                onChange={() => onRight(key as Right)}
                required
              />
              {label}
            </label>
          ))}
        </fieldset>
      )}
    </>
  );
}
