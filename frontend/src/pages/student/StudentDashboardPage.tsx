import {
  ArrowRight,
  Award,
  BookOpenCheck,
  CircleHelp,
  Clock3,
  Target,
  Trophy,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getApiErrorMessage, studentApi } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading, StatusPill } from "../../components/Primitives";
import type { StudentDashboard } from "../../types/api";
import { formatDateTime } from "../../utils/datetime";

export function StudentDashboardPage() {
  const [dashboard, setDashboard] = useState<StudentDashboard | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    studentApi
      .dashboard()
      .then(setDashboard)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
  }, []);

  if (error) return <Alert>{error}</Alert>;
  if (!dashboard) return <p className="py-8 text-sm text-slate-400">Loading your learning snapshot…</p>;

  const metrics = [
    { label: "Quizzes attempted", value: dashboard.distinct_quizzes_attempted, icon: BookOpenCheck, tone: "text-cyan-200 bg-cyan-300/10" },
    { label: "Passed", value: dashboard.passed_count, icon: Award, tone: "text-emerald-200 bg-emerald-300/10" },
    { label: "Failed", value: dashboard.failed_count, icon: Target, tone: "text-rose-200 bg-rose-300/10" },
    { label: "Average score", value: percent(dashboard.average_score), icon: Trophy, tone: "text-violet-200 bg-violet-300/10" },
    { label: "Highest score", value: percent(dashboard.highest_score), icon: Trophy, tone: "text-amber-200 bg-amber-300/10" },
    { label: "Questions answered", value: dashboard.total_questions_answered, icon: CircleHelp, tone: "text-sky-200 bg-sky-300/10" },
  ];

  return (
    <>
      <PageHeading
        eyebrow="Your learning snapshot"
        title="Welcome back"
        description="A steady practice rhythm makes a real difference. Pick up where you left off."
        action={<Link className="button-primary" to="/student/quizzes">Explore quizzes <ArrowRight size={15} /></Link>}
      />
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {metrics.map(({ label, value, icon: Icon, tone }) => (
          <article className="panel flex items-center gap-4 p-4" key={label}>
            <div className={`rounded-xl p-3 ${tone}`}><Icon size={19} /></div>
            <div>
              <p className="text-xs text-slate-500">{label}</p>
              <p className="mt-1 text-xl font-semibold text-white">{value}</p>
            </div>
          </article>
        ))}
      </section>

      <section className="panel mt-6 overflow-hidden">
        <div className="flex items-center justify-between border-b border-white/[0.07] px-5 py-4">
          <div>
            <h3 className="font-semibold text-white">Recent attempts</h3>
            <p className="mt-1 text-xs text-slate-500">Your latest finalized quiz results</p>
          </div>
          <Link className="text-xs font-medium text-cyan-300 hover:text-cyan-200" to="/student/attempts">
            View history
          </Link>
        </div>
        {dashboard.recent_attempts.length ? (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[780px]">
              <thead><tr><th>Assessment</th><th>Category</th><th>Status</th><th>Score</th><th>Finalized</th><th /></tr></thead>
              <tbody>
                {dashboard.recent_attempts.map((attempt) => (
                  <tr key={attempt.attempt_id}>
                    <td className="font-medium text-white">{attempt.title}</td>
                    <td>{attempt.category_name}</td>
                    <td><StatusPill status={attempt.status} /></td>
                    <td>
                      <span className={attempt.passed ? "font-semibold text-emerald-300" : "font-semibold text-rose-300"}>
                        {percent(attempt.percentage)}
                      </span>
                      <span className="ml-2 text-xs text-slate-500">{attempt.score}/{attempt.total_marks}</span>
                    </td>
                    <td className="text-xs">{formatDateTime(attempt.finalized_at)}</td>
                    <td className="text-right">
                      <Link className="table-action" to={`/student/attempts/${attempt.attempt_id}/result`}>Review</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-5">
            <EmptyState title="Your first result is waiting" description="Browse available quizzes to start building your progress." />
          </div>
        )}
      </section>
      <div className="mt-5 flex items-center gap-2 text-xs text-slate-500">
        <Clock3 size={14} /> {dashboard.total_finalized_attempts} finalized attempts across your quiz history.
      </div>
    </>
  );
}

function percent(score: number | null) {
  return score === null ? "—" : `${Number(score).toFixed(1)}%`;
}
