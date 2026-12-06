import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "FitScore: AI resume matcher",
  description: "Paste your resume and a job post. See your match score, the evidence behind it, and what to fix.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-950 text-slate-100 antialiased">
        <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
          <Link href="/" className="flex items-center gap-2 text-lg font-bold">
            <span className="grid size-8 place-items-center rounded-lg bg-emerald-400 text-slate-950">F</span> FitScore
          </Link>
          <nav className="flex gap-5 text-sm text-slate-300">
            <Link href="/" className="hover:text-white">New check</Link>
            <Link href="/history" className="hover:text-white">History</Link>
            <a href="https://github.com/osamaayub/fitscore" className="hover:text-white">GitHub</a>
          </nav>
        </header>
        <main className="mx-auto max-w-6xl px-6 pb-20">{children}</main>
      </body>
    </html>
  );
}
