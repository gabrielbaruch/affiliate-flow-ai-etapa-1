"use client";

export default function OffersError() {
  return (
    <main className="store">
      <h1>Página temporariamente indisponível</h1>
      <p>Tente de novo em alguns minutos.</p>
      <button type="button" onClick={() => window.location.reload()}>
        Tentar de novo
      </button>
    </main>
  );
}
