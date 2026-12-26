import Link from "@/modules/shell/link";

import { EntryForm } from "@/modules/analytics/entry-form";
import { daysAgo } from "@/modules/analytics/format";
import { requireAdmin } from "@/modules/auth/session";
import { AppShell } from "@/modules/shell/app-shell";

export default async function NewEntryPage() {
  const admin = await requireAdmin();
  return (
    <AppShell
      admin={admin}
      current="/resultados"
      title="Registrar números"
      action={<Link href="/resultados">Voltar ao resumo</Link>}
    >
      <EntryForm today={daysAgo(0)} />
    </AppShell>
  );
}
