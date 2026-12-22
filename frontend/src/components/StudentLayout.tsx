import {
  ArrowUpRight,
  BookOpen,
  BookOpenCheck,
  ChevronRight,
  LayoutDashboard,
  LogOut,
  Menu,
  Trophy,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import { ThemeToggle } from "./ThemeToggle";

const links = [
  { to: "/student", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/student/quizzes", label: "Discover quizzes", icon: BookOpen },
  { to: "/student/attempts", label: "My attempts", icon: BookOpenCheck },
  { to: "/student/leaderboard", label: "Leaderboard", icon: Trophy },
];

export function StudentLayout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const title =
    links.find((link) =>
      link.end ? pathname === link.to : pathname.startsWith(link.to),
    )?.label ?? "Quiz attempt";

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 lg:flex">
      {open && (
        <button
          aria-label="Close navigation"
          className="fixed inset-0 z-30 bg-slate-950/75 lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-white/10 bg-slate-950 px-5 py-6 transition-transform lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-2">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-cyan-300 text-slate-950">
              <BookOpenCheck size={21} />
            </div>
            <div>
              <p className="font-semibold tracking-tight">Quizboard</p>
              <p className="text-xs text-slate-500">Student workspace</p>
            </div>
          </div>
          <button aria-label="Close navigation" className="icon-button lg:hidden" onClick={() => setOpen(false)}>
            <X size={17} />
          </button>
        </div>
        <p className="mb-3 mt-10 px-3 text-[10px] font-bold uppercase tracking-[0.2em] text-slate-600">
          Learning
        </p>
        <nav className="space-y-1">
          {links.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition ${
                  isActive
                    ? "bg-cyan-300/10 text-cyan-200 ring-1 ring-inset ring-cyan-300/20"
                    : "text-slate-400 hover:bg-white/[0.04] hover:text-white"
                }`
              }
              end={end}
              key={to}
              onClick={() => setOpen(false)}
              to={to}
            >
              <Icon size={18} />
              {label}
              <ChevronRight className="ml-auto opacity-50" size={15} />
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto rounded-2xl border border-white/10 bg-white/[0.03] p-4">
          <p className="text-xs text-slate-500">Signed in as</p>
          <p className="mt-1 truncate text-sm font-medium text-white">{user?.name}</p>
          <button className="table-action mt-4 w-full justify-start" onClick={() => void logout()}>
            <LogOut size={14} /> Sign out
          </button>
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex h-[76px] items-center justify-between border-b border-white/10 bg-slate-950/90 px-5 backdrop-blur-xl md:px-8">
          <div className="flex items-center gap-3">
            <button aria-label="Open navigation" className="icon-button lg:hidden" onClick={() => setOpen(true)}>
              <Menu size={18} />
            </button>
            <div>
              <p className="text-xs text-slate-500">Student portal</p>
              <h1 className="text-sm font-semibold text-white">{title}</h1>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 text-xs text-slate-500 sm:flex">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              Your progress is saved
              <ArrowUpRight size={14} />
            </div>
            <ThemeToggle />
          </div>
        </header>
        <main className="mx-auto max-w-[1500px] px-5 py-7 md:px-8 md:py-9">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
