"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { apiSend } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { CopyButton } from "@/modules/content/copy-button";
import { SubmitButton } from "@/modules/shell/submit-button";

import { CodeField } from "./code-field";

export type TwoFactorStatus = {
  enabled: boolean;
  enabled_at: string | null;
  recovery_left: number;
  unavailable_reason: string | null;
};
type Setup = { secret: string; qr_code: string };
type Codes = { codes: string[] };

const FEW_CODES = 3;

function PasswordField({ id }: { id: string }) {
  return (
    <>
      <label htmlFor={id}>Senha atual</label>
      <input
        id={id}
        name="password"
        type="password"
        autoComplete="current-password"
        maxLength={128}
        required
      />
    </>
  );
}

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  return (
    <section>
      <h2>Guarde os códigos de recuperação</h2>
      <p className="notice" role="status">
        Eles aparecem só agora. Cada um permite entrar uma vez sem o celular. Guarde em um
        gerenciador de senhas ou em papel, longe do celular.
      </p>
      <ul className="recovery-codes">
        {codes.map((code) => (
          <li key={code}>
            <code>{code}</code>
          </li>
        ))}
      </ul>
      <div className="row-actions">
        <CopyButton text={codes.join("\n")} label="Copiar todos" />
        <button type="button" onClick={onDone}>
          Já guardei
        </button>
      </div>
    </section>
  );
}

export function TwoFactorPanel({ status }: { status: TwoFactorStatus }) {
  const router = useRouter();
  const [setup, setSetup] = useState<Setup | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit<T>(event: FormEvent<HTMLFormElement>, path: string, onDone: (data: T) => void) {
    event.preventDefault();
    const element = event.currentTarget;
    setPending(true);
    setError(null);
    const body = Object.fromEntries(new FormData(element));
    const result = await apiSend<T>("POST", `/auth/two-factor/${path}`, body);
    if (result.ok) {
      element.reset();
      onDone(result.data);
    } else {
      setError(result.message);
    }
    setPending(false);
  }

  const alert = error && (
    <p className="form-error" role="alert">
      {error}
    </p>
  );
  const showCodes = ({ codes }: Codes) => {
    setSetup(null);
    setCodes(codes);
  };

  if (codes) {
    return (
      <RecoveryCodes
        codes={codes}
        onDone={() => {
          setCodes(null);
          router.refresh();
        }}
      />
    );
  }

  if (setup) {
    return (
      <form className="security-form" onSubmit={(event) => submit<Codes>(event, "enable", showCodes)}>
        <h2>Leia o QR Code</h2>
        <p>
          No aplicativo autenticador do celular, escolha adicionar uma conta e aponte a câmera para a
          imagem.
        </p>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img className="qr-code" src={setup.qr_code} alt="QR Code para o aplicativo autenticador" />
        <p className="hint">
          Se não conseguir ler, digite esta chave no aplicativo:{" "}
          <code className="break-all">{setup.secret.match(/.{1,4}/g)?.join(" ")}</code>
        </p>
        <CodeField id="enable-code" label="Código de 6 dígitos que apareceu" autoFocus />
        {alert}
        <div className="row-actions">
          <SubmitButton disabled={pending}>
            Ativar
          </SubmitButton>
          <button
            type="button"
            className="secondary"
            onClick={() => {
              setSetup(null);
              setError(null);
            }}
          >
            Cancelar
          </button>
        </div>
      </form>
    );
  }

  if (!status.enabled) {
    return (
      <form className="security-form" onSubmit={(event) => submit<Setup>(event, "setup", setSetup)}>
        <h2>Verificação em duas etapas</h2>
        <p>
          <strong>Desligada.</strong> Com ela, entrar exige a senha e um código que muda a cada 30
          segundos no seu celular. Quem descobrir a senha não entra.
        </p>
        <p className="hint">
          Use um aplicativo gratuito, como Google Authenticator ou Microsoft Authenticator. As outras
          sessões abertas serão encerradas.
        </p>
        {status.unavailable_reason ? (
          <p className="notice">{status.unavailable_reason}</p>
        ) : (
          <>
            <PasswordField id="setup-password" />
            {alert}
            <SubmitButton disabled={pending}>
              Começar
            </SubmitButton>
          </>
        )}
      </form>
    );
  }

  return (
    <>
      <h2>Verificação em duas etapas</h2>
      <p>
        <strong className="ok">Ativa</strong>
        {status.enabled_at && ` desde ${formatDateTime(status.enabled_at)}`}. Códigos de recuperação
        restantes: {status.recovery_left}.
      </p>
      {status.recovery_left <= FEW_CODES && (
        <p className="notice">Restam poucos códigos de recuperação. Gere outros.</p>
      )}
      {alert}
      <details>
        <summary>Gerar novos códigos de recuperação</summary>
        <form
          className="security-form"
          onSubmit={(event) => submit<Codes>(event, "recovery-codes", showCodes)}
        >
          <p className="hint">Os códigos antigos deixam de valer.</p>
          <PasswordField id="renew-password" />
          <CodeField id="renew-code" label="Código do aplicativo ou de recuperação" recovery />
          <SubmitButton disabled={pending}>
            Gerar códigos
          </SubmitButton>
        </form>
      </details>
      <details>
        <summary>Desligar a verificação</summary>
        <form
          className="security-form"
          onSubmit={(event) => submit<null>(event, "disable", () => router.refresh())}
        >
          <p className="hint">O login volta a pedir só a senha.</p>
          <PasswordField id="disable-password" />
          <CodeField id="disable-code" label="Código do aplicativo ou de recuperação" recovery />
          <SubmitButton disabled={pending}>
            Desligar
          </SubmitButton>
        </form>
      </details>
    </>
  );
}
