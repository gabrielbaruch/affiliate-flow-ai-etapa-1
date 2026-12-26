import { apiFetch } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import { TwoFactorPanel, type TwoFactorStatus } from "@/modules/auth/two-factor-panel";
import { AppShell } from "@/modules/shell/app-shell";

export default async function SecurityPage() {
  const admin = await requireAdmin();
  const response = await apiFetch("/auth/two-factor");
  if (!response.ok) throw new Error(`Falha ao ler a segurança (HTTP ${response.status})`);
  const status: TwoFactorStatus = await response.json();
  return (
    <AppShell admin={admin} current="/seguranca" title="Segurança">
      <TwoFactorPanel status={status} />
    </AppShell>
  );
}
