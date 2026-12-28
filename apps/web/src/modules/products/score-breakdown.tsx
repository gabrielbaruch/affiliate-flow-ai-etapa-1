import { formatNumber } from "@/lib/format";

import type { Product } from "./types";

export function ScoreBreakdown({ score }: { score: Product["score"] }) {
  return (
    <section aria-labelledby="score-title">
      <h2 id="score-title">Pontuação comercial</h2>
      {score.value === null ? (
        <p>Sem nota: informe o preço e a comissão para calcular.</p>
      ) : (
        <p className="score">
          <strong>{formatNumber(score.value)}</strong> de 100
        </p>
      )}
      <ul className="factors">
        {score.factors.map((factor) => (
          <li key={factor.key}>
            <div className="factor-head">
              <span>{factor.label}</span>
              <span>
                {factor.points === null ? "–" : formatNumber(factor.points)} de{" "}
                {formatNumber(factor.max_points)}
              </span>
            </div>
            <p>{factor.reason}</p>
            <p className="hint">{factor.rule}</p>
          </li>
        ))}
      </ul>
      <p className="hint">
        Usa só o que você informou. Pesos e referências são critérios fixos do sistema, não dados de
        mercado, e a nota não prevê vendas.
      </p>
    </section>
  );
}
