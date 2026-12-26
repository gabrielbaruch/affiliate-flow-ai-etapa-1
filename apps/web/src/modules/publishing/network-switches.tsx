"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiSend } from "@/lib/api-client";
import Link from "@/modules/shell/link";

import type { NetworkSetting } from "./types";

const WARNING = {
  publishing:
    "Ligar a publicação por API nesta rede? Nada será enviado agora: cada publicação ainda pede a sua confirmação.",
  scheduling:
    "Ligar o agendamento? O sistema publicará sozinho, no horário, só o que você confirmar com data marcada.",
};

export function NetworkSwitches({ setting }: { setting: NetworkSetting }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { publishing_enabled: publishing, scheduling_enabled: scheduling } = setting;

  async function save(kind: "publishing" | "scheduling", on: boolean) {
    if (on && !window.confirm(WARNING[kind])) return;
    setPending(true);
    setError(null);
    const result = await apiSend("PUT", `/publications/settings/${setting.network}`, {
      publishing_enabled: kind === "publishing" ? on : publishing,
      scheduling_enabled: kind === "scheduling" ? on : scheduling && on,
    });
    setPending(false);
    if (!result.ok) setError(result.message);
    router.refresh();
  }

  return (
    <section aria-labelledby={`${setting.network}-title`}>
      <h2 id={`${setting.network}-title`}>{setting.label}</h2>
      {setting.accounts.length === 0 && (
        <p className="muted">
          Nenhuma conta conectada. <Link href="/conexoes">Conectar</Link>
        </p>
      )}
      <ul className="rows">
        {setting.accounts.map((account) => (
          <li key={account.id}>
            <div>
              <strong>{account.name}</strong>{" "}
              <span className={account.problem ? "fail" : "ok"}>
                {account.problem ? "Precisa de atenção" : "Conectada"}
              </span>
              <p className="muted">
                {account.problem ??
                  (account.validated
                    ? "Validada com uma publicação que você viu na rede."
                    : "Ainda não validada com uma publicação real.")}
              </p>
            </div>
          </li>
        ))}
      </ul>
      <label className="check">
        <input
          type="checkbox"
          checked={publishing}
          disabled={pending || (!publishing && setting.publishing_blocked !== null)}
          onChange={(event) => save("publishing", event.target.checked)}
        />
        Permitir publicação por API
      </label>
      {!publishing && setting.publishing_blocked && (
        <p className="hint">{setting.publishing_blocked}</p>
      )}
      {setting.can_schedule ? (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={scheduling}
              disabled={
                pending || (!scheduling && (!publishing || setting.scheduling_blocked !== null))
              }
              onChange={(event) => save("scheduling", event.target.checked)}
            />
            Permitir agendamento
          </label>
          {!scheduling && setting.scheduling_blocked && (
            <p className="hint">{setting.scheduling_blocked}</p>
          )}
        </>
      ) : (
        <p className="hint">Sem agendamento: no TikTok, você conclui cada envio no aplicativo.</p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
