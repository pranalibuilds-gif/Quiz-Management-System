import {
  Activity,
  BookOpenCheck,
  CircleHelp,
  GraduationCap,
  ShieldCheck,
  Target,
  Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { adminApi, getApiErrorMessage } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading } from "../../components/Primitives";
import type { AdminDashboard } from "../../types/api";

const chartTooltip = {
  contentStyle: {
    background: "#111827",
    border: "1px solid rgba(148, 163, 184, .18)",
    borderRadius: 12,
    color: "#e2e8f0",
  },
};

const metricCards = [
  { key: "total_students", label: "Active students", icon: Users, tone: "text-cyan-200 bg-cyan-300/10" },
  { key: "total_quizzes", label: "Total quizzes", icon: BookOpenCheck, tone: "text-violet-200 bg-violet-300/10" },
  { key: "total_questions", label: "Question bank", icon: CircleHelp, tone: "text-amber-200 bg-amber-300/10" },
  { key: "total_attempts", label: "Finalized attempts", icon: Activity, tone: "text-emerald-200 bg-emerald-300/10" },
] as const;

const percentage = (value: number | null) =>
  value === null ? "—" : `${Number(value).toFixed(1)}%`;

export function AdminDashboardPage() {
  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminApi
      .dashboard()
      .then(setDashboard)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)))
      .finally(() => setLoading(false));
  }, []);

  return (
    <>
      <PageHeading
        eyebrow="Platform pulse"
        title="A clear view of every assessment"
        description="Monitor learner activity, quiz health, and outcomes across the platform."
      />
      {error && <Alert>{error}</Alert>}
      {loading && <p className="py-8 text-sm text-slate-400">Loading platform analytics…</p>}
      {!loading && dashboard && (
        <div className="space-y-6">
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {metricCards.map(({ key, label, icon: Icon, tone }) => (
              <article className="panel p-5" key={key}>
                <div className="flex items-start justify-between">
                  <div>
                    <p className="text-sm text-slate-400">{label}</p>
                    <p className="mt-3 text-3xl font-semibold tracking-tight text-white">
                      {dashboard[key].toLocaleString()}
                    </p>
                  </div>
                  <div className={`rounded-xl p-2.5 ${tone}`}>
                    <Icon size={19} />
                  </div>
                </div>
              </article>
            ))}
          </section>

          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Metric label="Published" value={dashboard.published_quizzes} icon={<ShieldCheck size={17} />} />
            <Metric label="Drafts" value={dashboard.draft_quizzes} icon={<BookOpenCheck size={17} />} />
            <Metric label="Platform average" value={percentage(dashboard.average_score)} icon={<Target size={17} />} />
            <Metric
              label="Passed / failed"
              value={`${dashboard.passed_attempts} / ${dashboard.failed_attempts}`}
              icon={<GraduationCap size={17} />}
            />
          </section>

          <section className="grid gap-5 xl:grid-cols-[1.5fr_1fr]">
            <ChartPanel title="Attempt activity" subtitle="Daily finalized attempts · last 30 days">
              {dashboard.attempts_over_time.length ? (
                <ResponsiveContainer height={280} width="100%">
                  <AreaChart data={dashboard.attempts_over_time} margin={{ left: -20, right: 8, top: 10 }}>
                    <defs>
                      <linearGradient id="attempt-fill" x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor="#22d3ee" stopOpacity={0.28} />
                        <stop offset="95%" stopColor="#22d3ee" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="rgba(148,163,184,.1)" vertical={false} />
                    <XAxis dataKey="day" tickFormatter={shortDay} tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip {...chartTooltip} />
                    <Area dataKey="attempts_count" name="Attempts" type="monotone" stroke="#22d3ee" strokeWidth={2} fill="url(#attempt-fill)" />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <EmptyState title="No attempts in this period" description="Finalized attempts will appear here." />
              )}
            </ChartPanel>
            <ChartPanel title="Pass and fail" subtitle="Finalized attempt outcomes">
              {dashboard.passed_attempts + dashboard.failed_attempts > 0 ? (
                <ResponsiveContainer height={280} width="100%">
                  <PieChart>
                    <Pie
                      cx="50%"
                      cy="45%"
                      data={[
                        { name: "Passed", value: dashboard.pass_fail_ratio.passed_count },
                        { name: "Failed", value: dashboard.pass_fail_ratio.failed_count },
                      ]}
                      dataKey="value"
                      innerRadius={66}
                      outerRadius={96}
                      paddingAngle={4}
                    >
                      <Cell fill="#34d399" />
                      <Cell fill="#fb7185" />
                    </Pie>
                    <Tooltip {...chartTooltip} />
                    <Legend formatter={(value) => <span className="text-slate-400">{value}</span>} />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <EmptyState title="Waiting for results" description="Pass and fail counts show after submissions." />
              )}
            </ChartPanel>
          </section>

          <section className="grid gap-5 xl:grid-cols-2">
            <ChartPanel title="Student registrations" subtitle="Daily sign-ups · last 30 days">
              <ResponsiveContainer height={250} width="100%">
                <BarChart data={dashboard.registrations_over_time} margin={{ left: -20, right: 8, top: 10 }}>
                  <CartesianGrid stroke="rgba(148,163,184,.1)" vertical={false} />
                  <XAxis dataKey="day" tickFormatter={shortDay} tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip {...chartTooltip} />
                  <Bar dataKey="registrations_count" name="Registrations" fill="#818cf8" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartPanel>
            <ChartPanel title="Most popular quizzes" subtitle="Ranked by finalized attempts">
              {dashboard.most_popular_quizzes.length ? (
                <ResponsiveContainer height={250} width="100%">
                  <BarChart data={dashboard.most_popular_quizzes} layout="vertical" margin={{ left: 8, right: 14 }}>
                    <CartesianGrid stroke="rgba(148,163,184,.1)" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} hide />
                    <YAxis dataKey="title" type="category" width={140} tick={{ fill: "#94a3b8", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip {...chartTooltip} />
                    <Bar dataKey="attempts_count" name="Attempts" fill="#22d3ee" radius={[0, 5, 5, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <EmptyState title="No quiz activity yet" description="Popular quizzes appear after attempts are finalized." />
              )}
            </ChartPanel>
          </section>

          <section className="grid gap-5 xl:grid-cols-2">
            <DataList
              title="Popular categories"
              rows={dashboard.most_popular_categories.map((item) => ({
                id: item.category_id,
                label: item.category_name,
                value: item.attempts_count,
              }))}
            />
            <DataList
              title="Average quiz scores"
              rows={dashboard.average_quiz_scores.map((item) => ({
                id: item.quiz_id,
                label: item.title,
                value: item.average_score === null ? "—" : percentage(item.average_score),
              }))}
            />
          </section>
        </div>
      )}
    </>
  );
}

function shortDay(day: string) {
  const date = new Date(`${day}T00:00:00`);
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function Metric({
  label,
  value,
  icon,
}: {
  label: string;
  value: string | number;
  icon: React.ReactNode;
}) {
  return (
    <article className="panel flex items-center gap-3 p-4">
      <div className="rounded-lg bg-white/[0.05] p-2 text-slate-300">{icon}</div>
      <div>
        <p className="text-xs text-slate-500">{label}</p>
        <p className="mt-1 text-lg font-semibold text-white">{value}</p>
      </div>
    </article>
  );
}

function ChartPanel({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  return (
    <section className="panel min-w-0 p-5">
      <div className="mb-5">
        <h3 className="font-semibold text-white">{title}</h3>
        <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
      </div>
      {children}
    </section>
  );
}

function DataList({
  title,
  rows,
}: {
  title: string;
  rows: { id: string; label: string; value: string | number }[];
}) {
  return (
    <section className="panel p-5">
      <h3 className="font-semibold text-white">{title}</h3>
      {rows.length ? (
        <div className="mt-4 divide-y divide-white/[0.06]">
          {rows.slice(0, 5).map((row, index) => (
            <div className="flex items-center justify-between gap-4 py-3" key={row.id}>
              <div className="flex min-w-0 items-center gap-3">
                <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-white/[0.05] text-xs text-slate-400">
                  {index + 1}
                </span>
                <span className="truncate text-sm text-slate-300">{row.label}</span>
              </div>
              <span className="shrink-0 text-sm font-semibold text-white">{row.value}</span>
            </div>
          ))}
        </div>
      ) : (
        <p className="py-8 text-center text-sm text-slate-500">No analytics to show yet.</p>
      )}
    </section>
  );
}
