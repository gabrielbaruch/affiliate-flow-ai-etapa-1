"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

const MESSAGES: Record<number, string> = {
  401: "E-mail ou senha inválidos.",
  422: "Confira o e-mail e a senha informados.",
  429: "Muitas tentativas. Aguarde alguns minutos e tente novamente.",
};

export function LoginForm() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError(null);
    try {
      const response = await fetch("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      if (response.ok) {
        router.replace("/produtos");
        router.refresh();
        return;
      }
      setError(MESSAGES[response.status] ?? "O servidor não respondeu. Tente novamente.");
    } catch {
      setError("Sem conexão com o servidor. Tente novamente.");
    }
    setPending(false);
  }

  return (
    // method="post" impede que a senha vá para a URL se o envio ocorrer antes do JavaScript carregar.
    <form method="post" onSubmit={handleSubmit}>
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
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" disabled={pending}>
        {pending ? "Entrando…" : "Entrar"}
      </button>
    </form>
  );
}
