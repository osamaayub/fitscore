import "server-only";
import { getVercelOidcToken } from "@vercel/oidc";
import { cookies } from "next/headers";

/** Types mirror backend/app/domain/models.py */
export type Importance = "must" | "nice";
export type Verdict = "yes" | "partial" | "no";
export type RequirementResult = { skill: string; importance: Importance; verdict: Verdict; quote: string | null; reason: string; verified: boolean };
export type Rewrite = { before: string; after: string };
export type Analysis = {
  id: string; title: string; score: number; capped: boolean; requirements: RequirementResult[]; missing: string[];
  rewrites: Rewrite[]; summary: string; model: string; cached: boolean; created_at: string;
};
export type HistoryItem = { id: string; title: string; score: number; created_at: string };

const API = process.env.API_URL ?? "http://localhost:8000";
export const CLIENT_COOKIE = "fitscore_client";

/** Anonymous browser id. Set as an httpOnly cookie by the analyze route; read here for history. */
export async function clientId(): Promise<string | undefined> {
  return (await cookies()).get(CLIENT_COOKIE)?.value;
}

/**
 * On Vercel, every request carries a short-lived OIDC token signed by Vercel for this project.
 * The API checks it, so only this frontend can call the API. Locally there is none, and the API
 * (with OIDC_* unset) accepts any caller.
 */
async function authorization(): Promise<string | undefined> {
  if (!process.env.VERCEL) return undefined;
  try {
    return `Bearer ${await getVercelOidcToken()}`;
  } catch {
    return undefined;
  }
}

export async function api<T>(
  path: string,
  init?: RequestInit & { client?: string; ip?: string },
): Promise<{ ok: true; data: T } | { ok: false; status: number; message: string }> {
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  if (init?.client) headers.set("X-Client-Id", init.client);
  if (init?.ip) headers.set("X-Client-IP", init.ip);
  const auth = await authorization();
  if (auth) headers.set("Authorization", auth);
  try {
    const res = await fetch(`${API}${path}`, { ...init, headers, cache: "no-store" });
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      const detail = body?.detail;
      const message = typeof detail === "string" ? detail : Array.isArray(detail) ? humanize(detail[0]) : "Something went wrong.";
      return { ok: false, status: res.status, message };
    }
    return { ok: true, data: body as T };
  } catch {
    return { ok: false, status: 503, message: "The analysis server is not reachable. Is the backend running?" };
  }
}

function humanize(err: { loc?: string[]; type?: string; ctx?: { min_length?: number; max_length?: number } }) {
  const field = err?.loc?.at(-1) === "job" ? "Job post" : "Resume";
  if (err?.type === "string_too_short") return `${field} is too short (at least ${err.ctx?.min_length} characters).`;
  if (err?.type === "string_too_long") return `${field} is too long (max ${err.ctx?.max_length} characters).`;
  return `${field} is not valid.`;
}
