import Link from "next/link";
import { api, clientId, type HistoryItem } from "@/lib/api";

export default async function History() {
  const client = await clientId();
  const res = client ? await api<HistoryItem[]>("/api/analyses", { client }) : { ok: true as const, data: [] };
  const items = res.ok ? res.data : [];

  return (
    <div className="space-y-6 pt-4">
      <h1 className="text-3xl font-extrabold">Your checks</h1>
      {!res.ok && <p className="rounded-xl bg-red-500/10 p-4 text-red-300">{res.message}</p>}
      {res.ok && items.length === 0 && (
        <p className="text-slate-400">Nothing yet. <Link href="/" className="text-emerald-300 hover:underline">Run your first check</Link>.</p>
      )}
      <ul className="divide-y divide-white/5 overflow-hidden rounded-2xl border border-white/10">
        {items.map((i) => (
          <li key={i.id}>
            <Link href={`/a/${i.id}`} className="flex items-center justify-between bg-slate-900/40 p-4 hover:bg-slate-900">
              <span className="font-semibold">{i.title}</span>
              <span className="flex items-center gap-4 text-sm text-slate-400">
                {new Date(i.created_at).toLocaleDateString()}
                <span className="w-12 rounded-lg bg-slate-800 py-1 text-center font-bold text-white">{i.score}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
