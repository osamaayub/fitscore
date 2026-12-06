"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { SAMPLE_JOB, SAMPLE_RESUME } from "@/lib/samples";

const STEPS = ["Reading the job post", "Indexing your resume", "Finding evidence for each requirement", "Checking every quote", "Scoring"];

export function AnalyzeForm() {
  const router = useRouter();
  const [resume, setResume] = useState("");
  const [job, setJob] = useState("");
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 1600);
    return () => clearInterval(t);
  }, [busy]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setStep(0);
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ resume, job }) });
      const data = await res.json().catch(() => ({ message: "Something went wrong." }));
      if (!res.ok) throw new Error(data.message);
      router.push(`/a/${data.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="grid gap-5 md:grid-cols-2">
        <Field id="resume" label="Your resume" hint="Paste it as plain text" value={resume} onChange={setResume} min={200} max={20000} onSample={() => setResume(SAMPLE_RESUME)} />
        <Field id="job" label="The job post" hint="Paste the full description" value={job} onChange={setJob} min={100} max={12000} onSample={() => setJob(SAMPLE_JOB)} />
      </div>
      {error && <p role="alert" className="rounded-xl bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</p>}
      <button type="submit" disabled={busy || resume.length < 200 || job.length < 100} className="w-full rounded-xl bg-emerald-400 px-6 py-4 text-base font-semibold text-slate-950 transition hover:bg-emerald-300 disabled:cursor-not-allowed disabled:opacity-40">
        {busy ? `${STEPS[step]}...` : "Check my fit"}
      </button>
      {busy && (
        <ol className="grid gap-2 text-sm sm:grid-cols-5">
          {STEPS.map((s, i) => (
            <li key={s} className={`rounded-lg border px-3 py-2 ${i < step ? "border-emerald-400/40 text-emerald-300" : i === step ? "border-emerald-400 text-white" : "border-white/10 text-slate-500"}`}>{s}</li>
          ))}
        </ol>
      )}
    </form>
  );
}

function Field(p: { id: string; label: string; hint: string; value: string; onChange: (v: string) => void; min: number; max: number; onSample: () => void }) {
  const short = p.value.length > 0 && p.value.length < p.min;
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <label htmlFor={p.id} className="font-semibold">{p.label}</label>
        <button type="button" onClick={p.onSample} className="text-sm text-emerald-300 hover:underline">Use a sample</button>
      </div>
      <textarea id={p.id} value={p.value} onChange={(e) => p.onChange(e.target.value)} maxLength={p.max} rows={14} placeholder={p.hint}
        className="w-full resize-y rounded-xl border border-white/10 bg-slate-900/70 p-4 font-mono text-sm leading-relaxed outline-none focus:border-emerald-400" />
      <p className={`mt-1 text-xs ${short ? "text-amber-300" : "text-slate-500"}`}>{p.value.length.toLocaleString()} / {p.max.toLocaleString()} characters{short ? ` (min ${p.min})` : ""}</p>
    </div>
  );
}
