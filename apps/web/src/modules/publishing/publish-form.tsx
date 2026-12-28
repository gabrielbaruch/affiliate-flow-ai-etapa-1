"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { Post } from "@/modules/posts/types";
import Link from "@/modules/shell/link";
import { SubmitButton } from "@/modules/shell/submit-button";

import { NO_OPTIONS, TikTokOptions } from "./tiktok-options";
import { type Creator, type Mode, MODES, type NetworkSetting, type Publication } from "./types";

type Props = { post: Post; setting: NetworkSetting };

export function PublishForm({ post, setting }: Props) {
  const router = useRouter();
  const accounts = setting.accounts.filter(({ problem }) => problem === null);
  // Uma chave por abertura da tela: clicar duas vezes não gera dois pedidos.
  const [requestKey] = useState(() => crypto.randomUUID());
  const only = accounts.length === 1 ? accounts[0] : undefined;
  const [accountId, setAccountId] = useState(only?.id ?? "");
  const account = accounts.find(({ id }) => id === accountId);
  const [chosen, setChosen] = useState<Mode | null>(null);
  const mode = chosen && account?.modes.includes(chosen) ? chosen : (account?.modes[0] ?? null);
  const [feed, setFeed] = useState(true);
  const [when, setWhen] = useState("");
  const [later, setLater] = useState(false);
  const [creator, setCreator] = useState<Creator | null>(null);
  const [options, setOptions] = useState(NO_OPTIONS);
  const [commercial, setCommercial] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const tiktok = post.network === "tiktok";
  const direct = tiktok && mode === "direct";

  useEffect(() => {
    if (!direct || !accountId) return;
    let current = true;
    apiSend<Creator>("GET", `/publications/creator/${accountId}`).then((result) => {
      if (!current) return;
      if (result.ok) setCreator(result.data);
      else setError(result.message);
    });
    return () => {
      current = false;
    };
  }, [direct, accountId]);

  if (!setting.publishing_enabled || accounts.length === 0)
    return (
      <p className="notice">
        {accounts.length === 0
          ? "Nenhuma conta desta rede pode receber o vídeo agora."
          : "A publicação por API está desligada nesta rede."}{" "}
        <Link href="/central">Abrir a Central</Link>
      </p>
    );

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    const result = await apiSend<Publication>("POST", "/publications", {
      request_key: requestKey,
      post_id: post.id,
      base_revision: post.revision,
      connection_id: accountId,
      mode,
      // Sempre no horário de Brasília, como as outras datas do painel.
      scheduled_for: later ? `${when}:00-03:00` : null,
      options: direct ? options : tiktok ? {} : { share_to_feed: feed },
      confirmed,
    });
    if (!result.ok) {
      setPending(false);
      return setError(result.message);
    }
    router.push(`/central/${result.data.id}`);
  }

  const incomplete =
    direct &&
    (!creator || !options.privacy_level || (commercial && !options.own_brand && !options.branded));

  return (
    <form method="post" onSubmit={handleSubmit}>
      <label htmlFor="account">Conta de destino</label>
      <select
        id="account"
        value={accountId}
        onChange={(event) => {
          setAccountId(event.target.value);
          setCreator(null);
          setOptions(NO_OPTIONS);
          setCommercial(false);
          setConfirmed(false);
        }}
        required
      >
        <option value="">Escolha a conta</option>
        {accounts.map(({ id, name }) => (
          <option key={id} value={id}>
            {setting.label}: {name}
          </option>
        ))}
      </select>
      {account && account.modes.length > 1 && (
        <>
          <label htmlFor="mode">Forma de envio</label>
          <select
            id="mode"
            value={mode ?? ""}
            onChange={(event) => {
              setChosen(event.target.value as Mode);
              setConfirmed(false);
            }}
          >
            {account.modes.map((item) => (
              <option key={item} value={item}>
                {MODES[item]}
              </option>
            ))}
          </select>
        </>
      )}
      {account && !account.validated && (
        <p className="notice">
          Esta conta ainda não foi validada. Este envio é real: use um vídeo que você possa deixar
          no ar ou apagar depois.
        </p>
      )}
      {tiktok && mode === "draft" && (
        <p className="notice">
          O vídeo vai para a caixa de entrada do TikTok, <strong>sem a legenda</strong>. Copie a
          legenda ao lado, cole no aplicativo, ligue a opção de conteúdo comercial e publique por
          lá.
        </p>
      )}
      {direct && creator && (
        <TikTokOptions
          creator={creator}
          value={options}
          commercial={commercial}
          onChange={(value) => {
            setOptions(value);
            setConfirmed(false);
          }}
          onCommercial={setCommercial}
        />
      )}
      {!tiktok && (
        <label className="check">
          <input
            type="checkbox"
            checked={feed}
            onChange={(event) => setFeed(event.target.checked)}
          />
          Mostrar o Reel também no feed
        </label>
      )}
      {setting.scheduling_enabled && account?.validated && (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={later}
              onChange={(event) => {
                setLater(event.target.checked);
                setConfirmed(false);
              }}
            />
            Agendar para depois
          </label>
          {later && (
            <>
              <label htmlFor="when">Dia e hora, no horário de Brasília</label>
              <input
                id="when"
                type="datetime-local"
                value={when}
                onChange={(event) => {
                  setWhen(event.target.value);
                  setConfirmed(false);
                }}
                required
              />
              <p className="hint">
                O computador e o sistema precisam estar ligados nessa hora. Se não estiverem, nada é
                publicado com atraso: a Central avisa e espera você.
              </p>
            </>
          )}
        </>
      )}
      <label className="check">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        Conferi a conta, o vídeo, a legenda e o link, e autorizo este envio.
      </label>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <SubmitButton disabled={pending || !confirmed || !account || incomplete}>
        {pending
          ? "Registrando…"
          : later
            ? "Agendar publicação"
            : tiktok && mode === "draft"
              ? "Enviar rascunho ao TikTok"
              : "Publicar agora"}
      </SubmitButton>
    </form>
  );
}
