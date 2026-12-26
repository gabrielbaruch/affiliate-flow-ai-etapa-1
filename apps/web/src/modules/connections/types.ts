export const STATES = {
  connected: "Conectada",
  expiring: "Vence em breve",
  expired: "Vencida",
  revoked: "Acesso cancelado",
  missing_permission: "Falta permissão",
} as const;

export type Connection = {
  id: string;
  name: string;
  state: keyof typeof STATES;
  expires_at: string | null;
  connected_at: string;
  checked_at: string;
  validated_at: string | null;
  missing_permissions: string[];
};

export type Network = {
  key: "instagram" | "tiktok";
  label: string;
  permissions: string[];
  validated: boolean;
  unavailable_reason: string | null;
  redirect_uri: string;
  last_attempt: {
    status: "pending" | "succeeded" | "cancelled" | "failed";
    message: string | null;
    created_at: string;
  } | null;
  connections: Connection[];
};
