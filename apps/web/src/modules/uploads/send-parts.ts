export type PartResult =
  | { ok: true; received: number }
  /** retry: queda de conexão ou servidor ocupado, vale repetir a mesma parte. */
  | { ok: false; retry: boolean; message: string };

/** resumable: o que chegou continua guardado, e o envio pode seguir dali. */
export type SendResult = { ok: true } | { ok: false; resumable: boolean; message: string };

type Options = {
  total: number;
  /** Quanto o servidor já guardou. */
  from: number;
  partBytes: number;
  put: (offset: number, end: number) => Promise<PartResult>;
  onProgress: (received: number) => void;
  wait?: (milliseconds: number) => Promise<unknown>;
};

const pause = (milliseconds: number) =>
  new Promise((resolve) => setTimeout(resolve, milliseconds));
const TRIES = 5;

/**
 * Envia o arquivo parte por parte. A posição seguinte é sempre a que o servidor informa: uma
 * resposta perdida nunca duplica nem pula um trecho.
 */
export async function sendParts(options: Options): Promise<SendResult> {
  const { total, partBytes, put, onProgress, wait = pause } = options;
  let offset = options.from;
  let failures = 0;
  while (offset < total) {
    const result = await put(offset, Math.min(offset + partBytes, total));
    if (result.ok && result.received !== offset) {
      failures = 0;
      offset = result.received;
      onProgress(offset);
      continue;
    }
    failures += 1;
    if (!result.ok && !result.retry) {
      return { ok: false, resumable: false, message: result.message };
    }
    if (failures >= TRIES) {
      const message = result.ok ? "O envio não avançou." : result.message;
      return { ok: false, resumable: true, message };
    }
    await wait(1000 * 2 ** (failures - 1));
  }
  return { ok: true };
}
