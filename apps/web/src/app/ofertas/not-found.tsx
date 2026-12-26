import Link from "@/modules/shell/link";

export default function OffersNotFound() {
  return (
    <main className="store">
      <h1>Página não disponível</h1>
      <p>Este endereço não existe ou saiu do ar.</p>
      <p>
        <Link href="/ofertas">Ver todos os produtos</Link>
      </p>
    </main>
  );
}
