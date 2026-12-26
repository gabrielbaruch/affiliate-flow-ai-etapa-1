"use client";

export default function ErrorPage() {
  return (
    <main className="login">
      <h1>Servidor indisponível</h1>
      <p>A API não respondeu. Verifique se os serviços estão no ar e recarregue a página.</p>
      <button type="button" onClick={() => window.location.reload()}>
        Recarregar
      </button>
    </main>
  );
}
