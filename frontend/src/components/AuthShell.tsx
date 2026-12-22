import type { FormEvent, InputHTMLAttributes, ReactNode } from "react";
import { ThemeToggle } from "./ThemeToggle";

export function AuthShell({
  eyebrow,
  title,
  description,
  children,
  footer,
}: {
  eyebrow: string;
  title: string;
  description: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <main className="relative grid min-h-screen place-items-center overflow-hidden bg-slate-950 px-5 py-12 text-slate-100">
      <div className="absolute right-5 top-5">
        <ThemeToggle />
      </div>
      <div className="pointer-events-none absolute -left-40 -top-32 h-96 w-96 rounded-full bg-cyan-500/10 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-48 -right-32 h-[30rem] w-[30rem] rounded-full bg-indigo-500/10 blur-3xl" />
      <section className="relative w-full max-w-[440px] rounded-3xl border border-white/10 bg-slate-900/80 p-7 shadow-2xl shadow-black/30 backdrop-blur-xl sm:p-9">
        <div className="mb-8">
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-cyan-300/20 bg-cyan-300/10 px-3 py-1.5 text-xs font-semibold tracking-wide text-cyan-200">
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-300" />
            {eyebrow}
          </div>
          <h1 className="text-3xl font-semibold tracking-tight text-white">{title}</h1>
          <p className="mt-2 text-sm leading-6 text-slate-400">{description}</p>
        </div>
        {children}
        <div className="mt-7 border-t border-white/10 pt-5 text-center text-sm text-slate-400">
          {footer}
        </div>
      </section>
      <p className="absolute bottom-5 text-[11px] uppercase tracking-[0.18em] text-slate-600">
        Quizboard · Secure assessment workspace
      </p>
    </main>
  );
}

export function FormField({
  label,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="block space-y-2 text-sm font-medium text-slate-300">
      {label}
      <input {...props} className={`input-control ${props.className ?? ""}`} />
    </label>
  );
}

export function Alert({
  children,
  tone = "error",
}: {
  children: ReactNode;
  tone?: "error" | "success" | "info";
}) {
  const styles = {
    error: "border-rose-400/20 bg-rose-400/10 text-rose-200",
    success: "border-emerald-400/20 bg-emerald-400/10 text-emerald-200",
    info: "border-cyan-400/20 bg-cyan-400/10 text-cyan-100",
  };
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`notice ${styles[tone]}`}>
      {children}
    </div>
  );
}

export function Form({ onSubmit, children }: { onSubmit: (event: FormEvent) => void; children: ReactNode }) {
  return (
    <form className="space-y-4" onSubmit={onSubmit}>
      {children}
    </form>
  );
}
