import { ArrowLeft, ArrowRight, BookOpenCheck, CalendarClock, CircleHelp, Clock3, Trophy } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getApiErrorMessage, studentApi } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { PageHeading } from "../../components/Primitives";
import type { QuizStudentDetail } from "../../types/api";
import { formatDateTime } from "../../utils/datetime";

export function QuizDetailsPage() {
  const { quizId } = useParams();
  const navigate = useNavigate();
  const [quiz, setQuiz] = useState<QuizStudentDetail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!quizId) return;
    studentApi
      .quiz(quizId)
      .then(setQuiz)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
  }, [quizId]);

  const startOrResume = async () => {
    if (!quizId) return;
    setBusy(true);
    setError("");
    try {
      if (quiz?.has_active_attempt && quiz.active_attempt_id) {
        navigate(`/student/attempts/${quiz.active_attempt_id}`);
      } else {
        const attempt = await studentApi.start(quizId);
        navigate(`/student/attempts/${attempt.attempt_id}`);
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  if (!quiz) {
    return error ? <Alert>{error}</Alert> : <p className="py-8 text-sm text-slate-400">Loading assessment details…</p>;
  }

  const unavailable = quiz.attempts_remaining <= 0 && !quiz.has_active_attempt;

  return (
    <>
      <PageHeading
        eyebrow={quiz.category_name}
        title={quiz.title}
        description={quiz.description || "Review the assessment rules and available attempts before you begin."}
        action={<Link className="button-secondary" to="/student/quizzes"><ArrowLeft size={15} /> Browse quizzes</Link>}
      />
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_360px]">
        <section className="panel overflow-hidden">
          <div className="relative flex min-h-52 items-end bg-gradient-to-br from-indigo-500/25 via-cyan-300/10 to-slate-900 p-7">
            {quiz.thumbnail_url && <img alt="" className="absolute inset-0 h-full w-full object-cover opacity-40" src={quiz.thumbnail_url} />}
            <div className="absolute inset-0 bg-gradient-to-t from-slate-950/90 to-transparent" />
            <div className="relative">
              <span className="rounded-full border border-cyan-200/20 bg-cyan-200/10 px-3 py-1.5 text-xs font-semibold text-cyan-100">{quiz.category_name}</span>
              <h2 className="mt-4 max-w-2xl text-2xl font-semibold text-white">{quiz.title}</h2>
            </div>
          </div>
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            <InfoCard icon={<Clock3 size={17} />} label="Time limit" value={`${quiz.duration_minutes} minutes`} />
            <InfoCard icon={<CircleHelp size={17} />} label="Question bank" value={`${quiz.question_count} questions · ${quiz.total_marks} marks`} />
            <InfoCard icon={<Trophy size={17} />} label="Passing score" value={`${Number(quiz.passing_percentage)}%`} />
            <InfoCard icon={<BookOpenCheck size={17} />} label="Difficulty" value={quiz.difficulty.toLowerCase()} />
            <InfoCard icon={<ArrowRight size={17} />} label="Maximum attempts" value={`${quiz.max_attempts}`} />
            <InfoCard icon={<CalendarClock size={17} />} label="Available window" value={`${quiz.starts_at ? formatDateTime(quiz.starts_at) : "Now"} → ${quiz.ends_at ? formatDateTime(quiz.ends_at) : "No closing date"}`} />
          </div>
        </section>

        <aside className="panel h-fit p-5">
          <h3 className="font-semibold text-white">Your attempts</h3>
          <p className="mt-1 text-sm text-slate-500">Keep an eye on how many tries remain.</p>
          <div className="mt-5 rounded-2xl border border-white/[0.07] bg-slate-950/40 p-4">
            <div className="flex items-end justify-between">
              <span className="text-sm text-slate-400">Attempts used</span>
              <span className="text-lg font-semibold text-white">{quiz.attempts_used}<span className="text-sm text-slate-500"> / {quiz.max_attempts}</span></span>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/[0.06]">
              <div className="h-full rounded-full bg-cyan-300" style={{ width: `${Math.min(100, (quiz.attempts_used / quiz.max_attempts) * 100)}%` }} />
            </div>
            <p className="mt-3 text-xs text-slate-500">{quiz.attempts_remaining} attempts remaining</p>
          </div>
          {quiz.has_active_attempt && (
            <Alert tone="info">
              An attempt is already in progress. Resume it to continue with the same question order and saved answers.
            </Alert>
          )}
          {unavailable && <Alert>All attempts have been used. Review your previous results from attempt history.</Alert>}
          <button className="button-primary mt-5 w-full" disabled={busy || unavailable} onClick={() => void startOrResume()}>
            {busy ? "Opening attempt…" : quiz.has_active_attempt ? "Resume active attempt" : unavailable ? "No attempts remaining" : "Start quiz"}
            {!busy && <ArrowRight size={15} />}
          </button>
          <p className="mt-4 text-center text-[11px] leading-5 text-slate-500">
            Your answers are saved as you go. Once submitted, your result will be available for review.
          </p>
        </aside>
      </div>
    </>
  );
}

function InfoCard({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-white/[0.035] p-3.5">
      <span className="rounded-lg bg-white/[0.05] p-2 text-cyan-200">{icon}</span>
      <div>
        <p className="text-[11px] text-slate-500">{label}</p>
        <p className="mt-1 text-sm font-medium capitalize text-slate-200">{value}</p>
      </div>
    </div>
  );
}
