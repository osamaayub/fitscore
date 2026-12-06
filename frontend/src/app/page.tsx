import { AnalyzeForm } from "@/components/analyze-form";

export default function Home() {
  return (
    <div className="space-y-8 pt-6">
      <div className="max-w-3xl space-y-3">
        <h1 className="text-4xl font-extrabold tracking-tight md:text-5xl">Does your resume fit the job?</h1>
        <p className="text-lg text-slate-300">
          Get a match score you can trust: every point is backed by a line from your resume, and the AI can&apos;t invent skills you don&apos;t have.
        </p>
      </div>
      <AnalyzeForm />
    </div>
  );
}
