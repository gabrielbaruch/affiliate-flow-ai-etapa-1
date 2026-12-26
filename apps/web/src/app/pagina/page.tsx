import Link from "@/modules/shell/link";

import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import { LandingEditor } from "@/modules/landing/landing-editor";
import type { Landing } from "@/modules/landing/types";
import { AppShell } from "@/modules/shell/app-shell";

export default async function LandingAdminPage() {
  const admin = await requireAdmin();
  const landing = await apiGet<Landing>("/landing");
  return (
    <AppShell
      admin={admin}
      current="/pagina"
      title="Página pública"
      action={
        <>
          <Link href="/pagina/previa">Ver prévia</Link>
          {landing.published && (
            <a className="button" href="/ofertas" target="_blank">
              Abrir página
            </a>
          )}
        </>
      }
    >
      <LandingEditor landing={landing} />
    </AppShell>
  );
}
