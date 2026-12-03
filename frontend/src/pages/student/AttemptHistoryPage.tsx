import { ArrowRight, BookOpenCheck, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getApiErrorMessage, studentApi } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading, StatusPill } from "../../components/Primitives";
import type { AttemptSummary } from "../../types/api";
import { formatDateTime } from "../../utils/datetime";

export function AttemptHistoryPage() {
  const [attempts, setAttempts] = useState<AttemptSummary[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    studentApi
      .attempts()
      .then(setAttempts)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
  }, []);

  return (
    <>
      <PageHeading
        eyebrow="Your assessment record"
        title="Attempt history"
        description="Resume active attempts or revisit graded answers from your completed quizzes."
      />
      {error && <Alert>{error}</Alert>}
      {!attempts ? (
        <p className="py-8 text-sm text-slate-400">Loading attempt history…</p>
      ) : attempts.length ? (
        <section className="space-y-3">
          {attempts.map((attempt) => {
            const active = attempt.status === "IN_PROGRESS";
            return (
              <article className="panel flex flex-col gap-4 p-5 md:flex-row md:items-center md:justify-between" key={attempt.attempt_id}>
                <div className="flex min-w-0 items-start gap-4">
                  <div className={`mt-0.5 rounded-xl p-2.5 ${active ? "bg-cyan-300/10 text-cyan-200" : "bg-indigo-300/10 text-indigo-200"}`}>
                    {active ? <RotateCcw size={19} /> : <BookOpenCheck size={19} />}
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-semibold text-white">{attempt.title}</h3>
                      <StatusPill status={attempt.status} />
                    </div>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
                      <span>Started {formatDateTime(attempt.started_at)}</span>
                      {attempt.finalized_at && <span>Finalized {formatDateTime(attempt.finalized_at)}</span>}
                      {attempt.correct_count !== null && <span>{attempt.correct_count} correct · {attempt.incorrect_count} incorrect · {attempt.unanswered_count} unanswered</span>}
                    </div>
                  </div>
                </div>
                <div className="flex items-center justify-between gap-4 md:justify-end">
                  <div className="text-right">
                    <p className="font-semibold text-white">
                      {attempt.percentage === null ? "—" : `${Number(attempt.percentage).toFixed(1)}%`}
                    </p>
                    <p className="text-xs text-slate-500">
                      {attempt.score === null ? "In progress" : `${attempt.score} / ${attempt.total_marks}`}
                    </p>
                  </div>
                  <Link className="button-secondary" to={active ? `/student/attempts/${attempt.attempt_id}` : `/student/attempts/${attempt.attempt_id}/result`}>
                    {active ? "Resume" : "Review"} <ArrowRight size={14} />
                  </Link>
                </div>
              </article>
            );
          })}
        </section>
      ) : (
        <EmptyState title="No attempts yet" description="Start a quiz to create your assessment history." />
      )}
    </>
  );
}
