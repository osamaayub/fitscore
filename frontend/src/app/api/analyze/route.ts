import { cookies } from "next/headers";
import { type Analysis, api, CLIENT_COOKIE } from "@/lib/api";

/**
 * Backend-for-frontend: the browser talks to Next.js, Next.js talks to FastAPI.
 * The API URL never reaches the browser, and the anonymous client id lives in an httpOnly cookie.
 */
export async function POST(req: Request) {
  const jar = await cookies();
  let client = jar.get(CLIENT_COOKIE)?.value;
  if (!client) {
    client = crypto.randomUUID();
    jar.set(CLIENT_COOKIE, client, { httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", path: "/", maxAge: 60 * 60 * 24 * 365 });
  }
  const body = await req.json().catch(() => null);
  if (!body || typeof body.resume !== "string" || typeof body.job !== "string") {
    return Response.json({ message: "Send a resume and a job post." }, { status: 400 });
  }
  // Vercel's edge sets x-forwarded-for to the real visitor IP; the API uses it for a per-network limit.
  const ip = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || req.headers.get("x-real-ip") || undefined;
  const res = await api<Analysis>("/api/analyses", { method: "POST", body: JSON.stringify({ resume: body.resume, job: body.job }), client, ip });
  if (!res.ok) return Response.json({ message: res.message }, { status: res.status });
  return Response.json({ id: res.data.id, cached: res.data.cached });
}
