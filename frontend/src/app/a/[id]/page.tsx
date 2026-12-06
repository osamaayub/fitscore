import Link from "next/link";
import { notFound } from "next/navigation";
import { type Analysis, api, clientId, type RequirementResult } from "@/lib/api";

export default async function Result({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const client = await clientId();
  if (!client) notFound(); // results are owner-only: no browser id, nothing to show
  const res = await api<Analysis>(`/api/analyses/${id}`, { client });
  if (!res.ok) {
    if (res.status === 404) notFound();
    return <p className="rounded-xl bg-red-500/10 p-4 text-red-300">{res.message}</p>;
  }
  const a = res.data;
  const met = a.requirements.filter((r) => r.verdict !== "no").length;

  return (
    <div className="space-y-8 pt-4">
      <section className="grid items-center gap-8 rounded-3xl border border-white/10 bg-slate-900/60 p-8 md:grid-cols-[220px_1fr]">
        <ScoreRing score={a.score} />
        <div className="space-y-3">
          <p className="text-sm uppercase tracking-widest text-slate-400">Match for</p>
          <h1 className="text-3xl font-extrabold">{a.title}</h1>
          <p className="text-slate-300">{a.summary}</p>
          <p className="text-sm text-slate-400">
            {met} of {a.requirements.length} requirements shown in your resume
            {a.capped && <span className="ml-2 rounded-full bg-amber-400/15 px-2 py-0.5 text-amber-300">capped at 69: a must-have is missing</span>}
          </p>
        </div>
      </section>

      {a.missing.length > 0 && (
        <section>
          <h2 className="mb-3 text-xl font-bold">Gaps to close</h2>
          <div className="flex flex-wrap gap-2">
            {a.missing.map((m) => {
              const must = a.requirements.find((r) => r.skill === m)?.importance === "must";
              return <span key={m} className={`rounded-full px-3 py-1 text-sm ${must ? "bg-red-500/15 text-red-300" : "bg-slate-700/60 text-slate-300"}`}>{m}{must ? " (required)" : ""}</span>;
            })}
          </div>
        </section>
      )}

      <section>
        <h2 className="mb-3 text-xl font-bold">Requirement by requirement</h2>
        <div className="divide-y divide-white/5 overflow-hidden rounded-2xl border border-white/10">
          {a.requirements.map((r) => <Row key={r.skill} r={r} />)}
        </div>
      </section>

      {a.rewrites.length > 0 && (
        <section>
          <h2 className="mb-3 text-xl font-bold">Stronger bullets for this job</h2>
          <div className="space-y-3">
            {a.rewrites.map((w) => (
              <div key={w.before} className="grid gap-3 rounded-2xl border border-white/10 p-4 md:grid-cols-2">
                <p className="text-sm text-slate-400 line-through decoration-slate-600">{w.before}</p>
                <p className="text-sm text-emerald-200">{w.after}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      <p className="text-xs text-slate-500">
        Model: {a.model} · {a.cached ? "served from cache (no AI cost)" : "fresh analysis"} · <Link href="/" className="text-emerald-300 hover:underline">Check another job</Link>
      </p>
    </div>
  );
}

function Row({ r }: { r: RequirementResult }) {
  const icon = { yes: ["✓", "text-emerald-300 bg-emerald-400/15"], partial: ["~", "text-amber-300 bg-amber-400/15"], no: ["✕", "text-red-300 bg-red-500/15"] }[r.verdict];
  return (
    <div className="grid gap-3 bg-slate-900/40 p-4 md:grid-cols-[32px_260px_1fr]">
      <span className={`grid size-8 place-items-center rounded-lg font-bold ${icon[1]}`}>{icon[0]}</span>
      <div>
        <p className="font-semibold">{r.skill}</p>
        <p className="text-xs uppercase tracking-wide text-slate-500">{r.importance === "must" ? "required" : "nice to have"}</p>
      </div>
      <div className="text-sm">
        {r.quote ? <blockquote className="border-l-2 border-emerald-400/60 pl-3 text-slate-200">&ldquo;{r.quote}&rdquo;</blockquote> : r.verified && <p className="text-slate-400">{r.reason}</p>}
        {r.quote && <p className="mt-1 text-xs text-slate-500">{r.reason}</p>}
        {!r.verified && <p className="text-amber-300">AI claimed a match but its quote isn&apos;t in your resume, so it doesn&apos;t count.</p>}
      </div>
    </div>
  );
}

function ScoreRing({ score }: { score: number }) {
  const color = score >= 80 ? "#34d399" : score >= 60 ? "#fbbf24" : "#f87171";
  const c = 2 * Math.PI * 88;
  return (
    <div className="relative mx-auto size-52">
      <svg viewBox="0 0 200 200" className="size-full -rotate-90">
        <circle cx="100" cy="100" r="88" fill="none" stroke="#1e293b" strokeWidth="16" />
        <circle cx="100" cy="100" r="88" fill="none" stroke={color} strokeWidth="16" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - score / 100)} />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div><p className="text-6xl font-black" style={{ color }}>{score}</p><p className="text-sm text-slate-400">out of 100</p></div>
      </div>
    </div>
  );
}
