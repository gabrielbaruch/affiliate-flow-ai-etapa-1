"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { SubmitButton } from "@/modules/shell/submit-button";

import { CodeField } from "./code-field";

const UNAVAILABLE = "O servidor não respondeu. Tente novamente.";
const TOO_MANY = "Muitas tentativas. Aguarde alguns minutos e tente novamente.";
const PASSWORD_MESSAGES: Record<number, string> = {
  401: "E-mail ou senha inválidos.",
  422: "Confira o e-mail e a senha informados.",
  429: TOO_MANY,
};

type Step = "password" | "code";

export function LoginForm() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("password");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function send(path: string, body: object): Promise<Response | null> {
    setPending(true);
    setError(null);
    try {
      return await fetch(`/api/v1/auth/${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    } catch {
      setError("Sem conexão com o servidor. Tente novamente.");
      setPending(false);
      return null;
    }
  }

  function enter() {
    router.replace("/produtos");
    router.refresh();
  }

  async function handlePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const response = await send("login", {
      email: form.get("email"),
      password: form.get("password"),
    });
    if (!response) return;
    if (response.status === 202) setStep("code");
    else if (response.ok) return enter();
    else setError(PASSWORD_MESSAGES[response.status] ?? UNAVAILABLE);
    setPending(false);
  }

  async function handleCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const response = await send("login/code", { code: new FormData(element).get("code") });
    if (!response) return;
    if (response.ok) return enter();
    if (response.status === 410) {
      setStep("password");
      setError("O tempo ou as tentativas acabaram. Digite a senha de novo.");
    } else if (response.status === 401 || response.status === 409) {
      const data = await response.json().catch(() => null);
      setError(data?.detail ?? UNAVAILABLE);
      element.reset();
    } else if (response.status === 422) {
      setError("Confira o código informado.");
    } else {
      setError(response.status === 429 ? TOO_MANY : UNAVAILABLE);
    }
    setPending(false);
  }

  const alert = error && (
    <p className="form-error" role="alert">
      {error}
    </p>
  );

  if (step === "code") {
    return (
      <form key="code" method="post" onSubmit={handleCode}>
        <CodeField id="code" label="Código do aplicativo autenticador" recovery autoFocus />
        <p className="hint">Sem o celular? Digite um dos códigos de recuperação.</p>
        {alert}
        <SubmitButton disabled={pending}>
          {pending ? "Conferindo…" : "Entrar"}
        </SubmitButton>
        <button
          type="button"
          className="secondary"
          onClick={() => {
            setError(null);
            setStep("password");
          }}
        >
          Voltar
        </button>
      </form>
    );
  }

  return (
    // method="post" impede que a senha vá para a URL se o envio ocorrer antes do JavaScript carregar.
    <form key="password" method="post" onSubmit={handlePassword}>
      <label htmlFor="email">E-mail</label>
      <input id="email" name="email" type="email" autoComplete="username" required />
      <label htmlFor="password">Senha</label>
      <input
        id="password"
        name="password"
        type="password"
        autoComplete="current-password"
        maxLength={128}
        required
      />
      {alert}
      <SubmitButton disabled={pending}>
        {pending ? "Entrando…" : "Entrar"}
      </SubmitButton>
    </form>
  );
}
