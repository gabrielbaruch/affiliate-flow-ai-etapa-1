import { Suspense } from "react";

import { requireAdmin } from "@/modules/auth/session";
import { AppShell } from "@/modules/shell/app-shell";
import { StatusList } from "@/modules/system/status-list";

export default async function DashboardPage() {
  const admin = await requireAdmin();
  return (
    <AppShell admin={admin} current="/dashboard" title="Estado dos serviços">
      <Suspense fallback={<p>Consultando…</p>}>
        <StatusList />
      </Suspense>
    </AppShell>
  );
}
