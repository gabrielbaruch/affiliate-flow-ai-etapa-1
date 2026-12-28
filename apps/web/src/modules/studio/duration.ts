/** O vídeo ficou bem menor que o tempo pedido, a ponto de valer um aviso. */
export const isShort = (seconds: number, target: number) => seconds < target * 0.9;
