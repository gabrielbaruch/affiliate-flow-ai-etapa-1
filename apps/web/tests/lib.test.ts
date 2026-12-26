import assert from "node:assert/strict";
import { test } from "node:test";

import { contentSecurityPolicy } from "../src/lib/csp.ts";
import { formatDate, formatPrice, formatSize, parseDecimal, toInput } from "../src/lib/format.ts";
import { pickParams } from "../src/lib/search-params.ts";
import { axisTop } from "../src/modules/analytics/axis.ts";

test("parseDecimal entende o formato brasileiro e não adivinha o ambíguo", () => {
  assert.equal(parseDecimal("R$ 1.234,56"), "1234.56");
  assert.equal(parseDecimal("1234.56"), "1234.56");
  assert.equal(parseDecimal("1.234"), "1.234"); // três casas: a API recusa
  assert.equal(parseDecimal("  "), null);
  assert.equal(parseDecimal("abc"), "abc");
});

test("valores voltam para o campo como foram digitados", () => {
  assert.equal(toInput("1234.50"), "1234,50");
  assert.equal(toInput(null), "");
});

test("datas não mudam de dia por causa do fuso", () => {
  assert.equal(formatDate("2026-12-31"), "31/12/2026");
});

test("dinheiro e tamanho", () => {
  assert.equal(formatPrice("1234.5").replace(/\s/g, " "), "R$ 1.234,50");
  assert.equal(formatSize(1536), "1,5 KB");
  assert.equal(formatSize(5 * 1024 * 1024), "5 MB");
});

test("pickParams descarta o que é desconhecido, vazio ou repetido", async () => {
  const source = Promise.resolve({ q: " fone ", page: "", evil: "1", tag: ["a", "b"] });
  assert.deepEqual(await pickParams(source, ["q", "page", "tag"]), { q: "fone" });
});

test("o eixo do gráfico sempre cabe o maior valor", () => {
  for (const max of [0, 1, 3, 7, 99, 101, 2400, 1_000_000]) {
    const top = axisTop(max, true);
    assert.ok(top >= max && top % 2 === 0, `${max} -> ${top}`);
  }
  assert.equal(axisTop(2400, true), 3000);
  assert.ok(Math.abs(axisTop(0.3, false) - 0.3) < 1e-9);
});

test("a política de conteúdo de produção não abre brechas", () => {
  const policy = contentSecurityPolicy("abc", false);
  const script = policy.split("; ").find((rule) => rule.startsWith("script-src"));
  assert.equal(script, "script-src 'self' 'nonce-abc' 'strict-dynamic'");
  assert.ok(!policy.includes("ws:") && !policy.includes("*") && !policy.includes("http"));
  assert.ok(policy.includes("frame-ancestors 'none'") && policy.includes("base-uri 'none'"));
  assert.ok(contentSecurityPolicy("abc", true).includes("'unsafe-eval'"));
});
