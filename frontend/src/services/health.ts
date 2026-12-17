export interface Health {
  status: "ok";
  service: string;
  version: string;
  mode: "demo" | "aws" | "free";
  ai_processing_available: boolean;
  accounts: boolean;
  sign_up_open: boolean;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function getHealth(): Promise<Health> {
  const res = await fetch(`${API_URL}/api/v1/health`, { signal: AbortSignal.timeout(5000) });
  if (!res.ok) throw new Error(`Health check failed with ${res.status}`);
  const body = (await res.json()) as { success: boolean; data: Health | null };
  if (!body.success || !body.data) throw new Error("Health check returned an error");
  return body.data;
}
