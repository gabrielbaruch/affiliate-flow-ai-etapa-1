"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatSeconds } from "@/lib/format";
import type { Media } from "@/modules/media/types";
import type { VoiceStatus } from "@/modules/studio/types";
import { VoiceField } from "@/modules/studio/voice-field";
import { SubmitButton } from "@/modules/shell/submit-button";

import { AudioField } from "./audio-field";
import { RenderPanel } from "./render-panel";
import { SceneCard } from "./scene-card";
import {
  MAX_SCENES,
  MAX_SECONDS,
  type Scene,
  totalSeconds,
  type Video,
  type VideoJob,
  type VideoSpec,
  type VideoTemplate,
} from "./types";

type Props = {
  video: Video;
  templates: VideoTemplate[];
  jobs: VideoJob[];
  voices: VoiceStatus;
};
type Row = { key: number; scene: Scene };

const NEW_SCENE: Scene = {
  media_id: null,
  seconds: 4,
  text: "",
  caption: "",
  fit: "cover",
  motion: true,
  clip_start: 0,
  clip_volume: 0,
  move: "zoom_in",
  transition: "cut",
};

function describeField(field: string): string {
  const [, number, part] = field.split(".");
  return number ? `Cena ${number}, ${part === "text" ? "texto na tela" : "legenda"}` : "Aviso";
}

export function VideoEditor({ video, templates, jobs, voices }: Props) {
  const router = useRouter();
  const [title, setTitle] = useState(video.title);
  const [settings, setSettings] = useState(() => withoutScenes(video.spec));
  const [rows, setRows] = useState<Row[]>(() =>
    video.spec.scenes.map((scene, key) => ({ key, scene })),
  );
  const [library, setLibrary] = useState(() => new Map(video.media.map((m) => [m.id, m])));
  const [confirmed, setConfirmed] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [pending, setPending] = useState(false);

  const scenes = rows.map(({ scene }) => scene);
  const spec: VideoSpec = { ...settings, scenes };
  const saved = JSON.stringify([video.title, sorted(video.spec)]);
  const changed = JSON.stringify([title, sorted(spec)]) !== saved;
  const total = totalSeconds(scenes);
  const narration = settings.narration_id ? library.get(settings.narration_id) : undefined;
  const narrationSeconds = (narration?.duration_ms ?? 0) / 1000;
  const unconfirmed = video.problems.some((problem) => problem.includes("alertas"));

  useEffect(() => {
    if (!changed || pending) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed, pending]);

  function remember(media?: Media | null) {
    if (media) setLibrary((current) => new Map(current).set(media.id, media));
  }

  function changeSettings(values: Partial<VideoSpec>) {
    setSettings((current) => ({ ...current, ...values }));
    setConfirmed(false);
  }

  function changeScene(key: number, values: Partial<Scene>, media?: Media) {
    remember(media);
    setConfirmed(false);
    setRows((current) =>
      current.map((row) =>
        row.key === key ? { ...row, scene: { ...row.scene, ...values } } : row,
      ),
    );
  }

  function move(index: number, step: -1 | 1) {
    setRows((current) => {
      const next = [...current];
      next.splice(index + step, 0, ...next.splice(index, 1));
      return next;
    });
  }

  function addScene() {
    setRows((current) => [
      ...current,
      { key: Math.max(...current.map(({ key }) => key)) + 1, scene: NEW_SCENE },
    ]);
  }

  function fitToNarration() {
    // Arredonda para cima, para a voz nunca ser cortada.
    const factor = narrationSeconds / total;
    setRows((current) =>
      current.map((row) => {
        const seconds = Math.ceil(row.scene.seconds * factor * 10) / 10;
        return {
          ...row,
          scene: { ...row.scene, seconds: Math.min(Math.max(seconds, 1), 30) },
        };
      }),
    );
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setMessage(null);
    const result = await apiSend<Video>("PUT", `/videos/${video.id}`, {
      base_revision: video.revision,
      title,
      spec,
      claims_confirmed: confirmed,
    });
    setPending(false);
    if (!result.ok) {
      setNeedsConfirmation(result.message.includes("alertas"));
      return setMessage({ text: result.message, failed: true });
    }
    setTitle(result.data.title);
    setSettings(withoutScenes(result.data.spec));
    setRows(result.data.spec.scenes.map((scene, key) => ({ key, scene })));
    setNeedsConfirmation(false);
    setMessage({ text: "Vídeo salvo.", failed: false });
    router.refresh();
  }

  return (
    <div className="detail">
      <form method="post" onSubmit={handleSubmit}>
        <label htmlFor="video-title">Título interno</label>
        <input
          id="video-title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          minLength={2}
          maxLength={200}
          required
        />
        <label htmlFor="video-template">Modelo vertical (9:16)</label>
        <select
          id="video-template"
          value={settings.template}
          onChange={(event) => changeSettings({ template: event.target.value })}
          aria-describedby="template-hint"
        >
          {templates.map(({ key, label }) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <p className="hint" id="template-hint">
          {templates.find(({ key }) => key === settings.template)?.description}
        </p>
        <label className="check">
          <input
            type="checkbox"
            checked={settings.disclosure}
            onChange={(event) => changeSettings({ disclosure: event.target.checked })}
          />
          Mostrar o aviso “Publicidade” durante todo o vídeo
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={settings.simulation}
            disabled={video.style === "unboxing"}
            onChange={(event) => changeSettings({ simulation: event.target.checked })}
          />
          Mostrar o aviso “Simulação” durante todo o vídeo
        </label>
        <div className="columns">
          <div>
            <label htmlFor="caption-style">Legendas</label>
            <select
              id="caption-style"
              value={settings.caption_style}
              onChange={(event) =>
                changeSettings({ caption_style: event.target.value as VideoSpec["caption_style"] })
              }
            >
              <option value="block">Frase inteira</option>
              <option value="words">Palavra em destaque</option>
            </select>
          </div>
          <div>
            <label htmlFor="pace">Ritmo</label>
            <select
              id="pace"
              value={settings.pace}
              onChange={(event) =>
                changeSettings({ pace: event.target.value as VideoSpec["pace"] })
              }
            >
              <option value="calm">Calmo</option>
              <option value="dynamic">Dinâmico</option>
            </select>
          </div>
          <div>
            <label htmlFor="resolution">MP4 final</label>
            <select
              id="resolution"
              value={settings.resolution}
              onChange={(event) =>
                changeSettings({
                  resolution: Number(event.target.value) as VideoSpec["resolution"],
                })
              }
            >
              <option value={1080}>1080 × 1920</option>
              <option value={720}>720 × 1280, mais leve</option>
            </select>
          </div>
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={settings.effects}
            onChange={(event) => changeSettings({ effects: event.target.checked })}
          />
          Efeito sonoro nas passagens entre cenas
        </label>

        <h2>Cenas</h2>
        <p className="hint">
          Emojis não aparecem nos textos do vídeo. Um clipe mais curto que a cena para no último
          quadro.
        </p>
        <ol className="scenes">
          {rows.map(({ key, scene }, index) => (
            <SceneCard
              key={key}
              number={index + 1}
              count={rows.length}
              scene={scene}
              voiced={!!settings.voice}
              media={scene.media_id ? library.get(scene.media_id) : undefined}
              onChange={(values, media) => changeScene(key, values, media)}
              onMove={(step) => move(index, step)}
              onRemove={() => setRows(rows.filter((row) => row.key !== key))}
            />
          ))}
        </ol>
        <div className="scene-media">
          <button
            type="button"
            className="secondary"
            onClick={addScene}
            disabled={rows.length >= MAX_SCENES}
          >
            Adicionar cena
          </button>
          <span className={total > MAX_SECONDS ? "form-error" : undefined}>
            {settings.voice && "Ao salvar, a fala redefine a duração. "}Duração total: {Number.isNaN(total) ? "—" : formatSeconds(total)} (máximo de 3 minutos)
          </span>
        </div>

        <h2>Áudio</h2>
        <VoiceField
          status={voices}
          value={settings.voice}
          speed={settings.voice_speed}
          onChange={(voice) =>
            changeSettings(voice ? { voice, narration_id: null } : { voice: null })
          }
          onSpeed={(voice_speed) => changeSettings({ voice_speed })}
        />
        <p className="hint">
          A voz lê a legenda de cada cena ou, sem legenda, o texto na tela. É uma voz sintética: veja
          se a rede social pede para avisar.
        </p>
        <AudioField
          label="Narração gravada"
          hint="Um áudio gravado por você, no lugar da voz do sistema."
          media={narration}
          volume={settings.narration_volume}
          onPick={(media) => {
            remember(media);
            changeSettings(media ? { narration_id: media.id, voice: null } : { narration_id: null });
          }}
          onVolume={(narration_volume) => changeSettings({ narration_volume })}
        />
        {narrationSeconds > total + 0.2 && (
          <p className="notice">
            A narração tem {formatSeconds(narrationSeconds)} e as cenas somam {formatSeconds(total)}.{" "}
            <button type="button" className="secondary" onClick={fitToNarration}>
              Ajustar cenas à narração
            </button>
          </p>
        )}
        <AudioField
          label="Trilha"
          hint="Repete até o fim e abaixa sozinha durante a narração. Exige licença comprovada."
          media={settings.soundtrack_id ? library.get(settings.soundtrack_id) : undefined}
          volume={settings.soundtrack_volume}
          needsProof
          onPick={(media) => {
            remember(media);
            changeSettings({ soundtrack_id: media?.id ?? null });
          }}
          onVolume={(soundtrack_volume) => changeSettings({ soundtrack_volume })}
        />

        {(video.issues.length > 0 || needsConfirmation) && (
          <div className="notice">
            <strong>Trechos para revisar</strong>
            {video.issues.length > 0 && !needsConfirmation && (
              <ul>
                {video.issues.map((issue, index) => (
                  <li key={index}>
                    {describeField(issue.field)}
                    {issue.excerpt && `, “${issue.excerpt}”`}: {issue.message}
                  </li>
                ))}
              </ul>
            )}
            {needsConfirmation && (
              <p>
                Corrija os trechos citados abaixo. Mantenha só o que for verdade e não estiver no
                cadastro do produto.
              </p>
            )}
            <label className="check">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(event) => setConfirmed(event.target.checked)}
              />
              Revisei: o que escrevi é verdade e posso comprovar.
            </label>
          </div>
        )}
        {message && (
          <p
            className={message.failed ? "form-error" : "ok"}
            role={message.failed ? "alert" : "status"}
          >
            {message.text}
          </p>
        )}
        <SubmitButton disabled={pending || !(changed || (unconfirmed && confirmed))}>
          {pending ? "Salvando…" : "Salvar vídeo"}
        </SubmitButton>
      </form>
      <RenderPanel video={video} initialJobs={jobs} unsaved={changed} />
    </div>
  );
}

function withoutScenes(spec: VideoSpec): Omit<VideoSpec, "scenes"> {
  const settings: Partial<VideoSpec> = { ...spec };
  delete settings.scenes;
  return settings as Omit<VideoSpec, "scenes">;
}

/** A API devolve as chaves em outra ordem; compara pelo conteúdo. */
function sorted(spec: VideoSpec) {
  const order = (value: object) => Object.entries(value).sort(([a], [b]) => a.localeCompare(b));
  return order({ ...spec, scenes: spec.scenes.map(order) });
}
