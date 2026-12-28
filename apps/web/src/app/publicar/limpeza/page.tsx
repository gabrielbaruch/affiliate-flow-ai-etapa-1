import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import { AppShell } from "@/modules/shell/app-shell";
import Link from "@/modules/shell/link";
import { RetentionPanel } from "@/modules/uploads/retention-panel";
import type { Retention } from "@/modules/uploads/types";

export default async function RetentionPage() {
  const admin = await requireAdmin();
  const retention = await apiGet<Retention>("/video-retention");
  return (
    <AppShell
      admin={admin}
      current="/publicar"
      title="Limpeza automática"
      action={<Link href="/publicar">Voltar</Link>}
    >
      <RetentionPanel initial={retention} />
    </AppShell>
  );
}
