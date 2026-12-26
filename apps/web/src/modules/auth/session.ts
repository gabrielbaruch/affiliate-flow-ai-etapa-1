import "server-only";

import { redirect } from "next/navigation";

import { apiFetch } from "@/lib/api-server";

export type Admin = { id: string; email: string };

export async function getAdmin(): Promise<Admin | null> {
  const response = await apiFetch("/auth/me");
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`Falha ao validar a sessão (HTTP ${response.status})`);
  return response.json();
}

/** Chame no início de toda página protegida. */
export async function requireAdmin(): Promise<Admin> {
  const admin = await getAdmin();
  if (!admin) redirect("/login");
  return admin;
}
