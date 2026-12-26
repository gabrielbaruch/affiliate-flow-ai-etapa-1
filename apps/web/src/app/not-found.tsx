import Link from "@/modules/shell/link";

export default function NotFound() {
  return (
    <main className="login">
      <h1>Página não encontrada</h1>
      <p>O endereço não existe ou o registro não foi localizado.</p>
      <Link href="/produtos">Ir para produtos</Link>
    </main>
  );
}
