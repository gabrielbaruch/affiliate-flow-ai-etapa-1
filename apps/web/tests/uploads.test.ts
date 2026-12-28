import assert from "node:assert/strict";
import { test } from "node:test";

import { type PartResult, sendParts } from "../src/modules/uploads/send-parts.ts";

/** Servidor de mentira: guarda o que chegou e falha quando o roteiro manda. */
function server(total: number, script: ("ok" | "lost" | "down" | "refused")[] = []) {
  const stored: number[] = [];
  const put = async (offset: number, end: number): Promise<PartResult> => {
    const step = script.shift() ?? "ok";
    if (step === "refused") return { ok: false, retry: false, message: "Formato não aceito." };
    if (step === "down") return { ok: false, retry: true, message: "Sem conexão." };
    if (offset === stored.length) for (let at = offset; at < end; at += 1) stored.push(at);
    if (step === "lost") return { ok: false, retry: true, message: "Sem conexão." };
    return { ok: true, received: stored.length };
  };
  const seen: number[] = [];
  const run = (from = 0) =>
    sendParts({
      total,
      from,
      partBytes: 4,
      put,
      onProgress: (n) => seen.push(n),
      wait: async () => {},
    });
  return { stored, seen, run };
}

test("o arquivo chega inteiro, na ordem, mesmo com quedas e respostas perdidas", async () => {
  const fake = server(10, ["ok", "lost", "down", "ok", "lost"]);
  assert.deepEqual(await fake.run(), { ok: true });
  assert.deepEqual(fake.stored, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
  assert.equal(fake.seen.at(-1), 10);
});

test("para depois de cinco quedas seguidas e continua do que o servidor guardou", async () => {
  const fake = server(10, ["ok", "down", "down", "down", "down", "down"]);
  assert.deepEqual(await fake.run(), {
    ok: false,
    resumable: true,
    message: "Sem conexão.",
  });
  assert.equal(fake.stored.length, 4);
  assert.deepEqual(await fake.run(4), { ok: true });
  assert.equal(fake.stored.length, 10);
});

test("recusa do servidor não é repetida", async () => {
  assert.deepEqual(await server(10, ["refused"]).run(), {
    ok: false,
    resumable: false,
    message: "Formato não aceito.",
  });
});
