import type { ReactNode } from "react";

export function PageHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-7 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-300">{eyebrow}</p>
        <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white md:text-3xl">{title}</h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">{description}</p>
      </div>
      {action}
    </div>
  );
}

export function StatusPill({ status }: { status: string }) {
  const tone =
    status === "ACTIVE" || status === "PUBLISHED" || status === "COMPLETED"
      ? "bg-emerald-400/10 text-emerald-300 ring-emerald-300/20"
      : status === "INACTIVE" || status === "EXPIRED" || status === "UNPUBLISHED"
        ? "bg-amber-400/10 text-amber-200 ring-amber-300/20"
        : status === "IN_PROGRESS"
          ? "bg-sky-400/10 text-sky-200 ring-sky-300/20"
          : "bg-slate-400/10 text-slate-300 ring-white/10";
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-[10px] font-bold tracking-wide ring-1 ring-inset ${tone}`}>
      {status.replaceAll("_", " ")}
    </span>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-white/10 px-6 py-12 text-center">
      <p className="font-medium text-slate-200">{title}</p>
      <p className="mt-2 text-sm text-slate-500">{description}</p>
    </div>
  );
}

export function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-slate-950/80 p-4 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        aria-labelledby="modal-title"
        aria-modal="true"
        className="panel w-full max-w-3xl p-6 shadow-2xl"
        role="dialog"
      >
        <div className="mb-5 flex items-center justify-between gap-4">
          <h3 className="text-lg font-semibold text-white" id="modal-title">
            {title}
          </h3>
          <button aria-label="Close dialog" className="icon-button" onClick={onClose}>
            ×
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}
