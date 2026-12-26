import "server-only";

import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

const API_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

/** Chama a API a partir do servidor, repassando o cookie de sessão de quem fez a requisição. */
export async function apiFetch(path: string): Promise<Response> {
  const cookieHeader = (await cookies()).toString();
  return fetch(`${API_URL}/api/v1${path}`, {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
    cache: "no-store",
    signal: AbortSignal.timeout(15_000),
  });
}

/** Lê JSON da API. Sem sessão vai para o login; 404 e 422 viram página não encontrada. */
export async function apiGet<T>(path: string): Promise<T> {
  const response = await apiFetch(path);
  if (response.status === 401) redirect("/login");
  if (response.status === 404 || response.status === 422) notFound();
  if (!response.ok) throw new Error(`Falha na API (HTTP ${response.status})`);
  return response.json();
}

/** Lê dados públicos, sem repassar a sessão de quem visita. */
export async function publicGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}/api/v1/public${path}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(15_000),
  });
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error(`Falha na API (HTTP ${response.status})`);
  return response.json();
}

/** Lê uma listagem; devolve null quando algum filtro é inválido. */
export async function apiList<T>(path: string, query: URLSearchParams): Promise<T | null> {
  const response = await apiFetch(`${path}?${query}`);
  if (response.status === 401) redirect("/login");
  if (response.status === 422) return null;
  if (!response.ok) throw new Error(`Falha na API (HTTP ${response.status})`);
  return response.json();
}
