import { apiFetch } from "@/lib/api-server";

const LABELS: Record<string, string> = {
  database: "Banco de dados",
  migrations: "Migrações",
  redis: "Redis",
  worker: "Worker de tarefas",
  publisher: "Publicador",
};

export async function StatusList() {
  const response = await apiFetch("/system/status");
  if (!response.ok) return <p role="alert">Não foi possível consultar o estado dos serviços.</p>;
  const { checks } = (await response.json()) as { checks: Record<string, string> };

  return (
    <ul className="status-list">
      {Object.entries(checks).map(([name, value]) => (
        <li key={name}>
          <span>{LABELS[name] ?? name}</span>
          <strong className={value === "ok" ? "ok" : "fail"}>
            {value === "ok" ? "Funcionando" : "Com falha"}
          </strong>
        </li>
      ))}
    </ul>
  );
}
