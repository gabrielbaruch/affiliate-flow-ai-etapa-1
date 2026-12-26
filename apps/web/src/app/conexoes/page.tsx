import { apiGet } from "@/lib/api-server";
import { requireAdmin } from "@/modules/auth/session";
import { NetworkCard } from "@/modules/connections/network-card";
import type { Network } from "@/modules/connections/types";
import { AppShell } from "@/modules/shell/app-shell";

export default async function ConnectionsPage() {
  const admin = await requireAdmin();
  const networks = await apiGet<Network[]>("/connections");
  return (
    <AppShell admin={admin} current="/conexoes" title="Conexões">
      <div className="narrow">
        <p>
          O login acontece no site oficial de cada rede. O sistema nunca pede nem guarda a sua
          senha, e o acesso recebido fica cifrado.
        </p>
        <p className="muted">
          Conectar não publica nada. A publicação ainda não existe no sistema: por enquanto, use o
          pacote de <strong>Publicações</strong>.
        </p>
        {networks.map((network) => (
          <NetworkCard key={network.key} network={network} />
        ))}
      </div>
    </AppShell>
  );
}
