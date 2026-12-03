import { Alert } from "../../components/AuthShell";
import { ArrowLeft, ArrowRight, Check, Clock3, Flag, LoaderCircle, RotateCcw, Send, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getApiErrorMessage, studentApi } from "../../api/http";
import { EmptyState, Modal, StatusPill } from "../../components/Primitives";
import type { ActiveAttempt, AttemptResult, UUID } from "../../types/api";

type SaveState = "saving" | "saved" | "error";
type QuestionAnswerMap = Record<UUID, UUID | null>;

export function QuizAttemptPage() {
  const { attemptId } = useParams();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState<ActiveAttempt | null>(null);
  const [answers, setAnswers] = useState<QuestionAnswerMap>({});
  const [saveStates, setSaveStates] = useState<Record<UUID, SaveState>>({});
  const [clockOffsetMs, setClockOffsetMs] = useState(0);
  const [remainingMs, setRemainingMs] = useState(0);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState("");
  const submitLock = useRef(false);
  const autoSubmitTriggered = useRef(false);
  const failedSaveQuestions = useRef(new Set<UUID>());
  const saveQueues = useRef(new Map<UUID, Promise<void>>());

  const goToResult = useCallback(
    (result: AttemptResult) => {
      navigate(`/student/attempts/${result.attempt_id}/result`, {
        replace: true,
        state: { result },
      });
    },
    [navigate],
  );

  const loadAttempt = useCallback(async () => {
    if (!attemptId) return;
    try {
      const active = await studentApi.activeAttempt(attemptId);
      setAttempt(active);
      setAnswers(
        Object.fromEntries(
          active.questions.map((question) => [question.id, question.selected_option_id]),
        ),
      );
      const offset = Date.parse(active.server_now) - Date.now();
      setClockOffsetMs(offset);
      setRemainingMs(Math.max(0, Date.parse(active.expires_at) - (Date.now() + offset)));
    } catch (requestError) {
      if (isFinalizedConflict(requestError)) {
        const result = await studentApi.attempt(attemptId);
        goToResult(result);
      } else {
        setError(getApiErrorMessage(requestError));
      }
    } finally {
      setLoading(false);
    }
  }, [attemptId, goToResult]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadAttempt(), 0);
    return () => window.clearTimeout(timer);
  }, [loadAttempt]);

  const questions = attempt?.questions ?? [];
  const answeredCount = useMemo(
    () => Object.values(answers).filter((optionId) => optionId !== null).length,
    [answers],
  );
  const unansweredCount = questions.length - answeredCount;
  const currentQuestion = questions[currentIndex];
  const currentSelection = currentQuestion ? answers[currentQuestion.id] ?? null : null;
  const expired = remainingMs <= 0;

  useEffect(() => {
    if (!attempt) return;
    const updateTime = () => {
      setRemainingMs(
        Math.max(0, Date.parse(attempt.expires_at) - (Date.now() + clockOffsetMs)),
      );
    };
    const interval = window.setInterval(updateTime, 250);
    return () => window.clearInterval(interval);
  }, [attempt, clockOffsetMs]);

  const submitAttempt = useCallback(async () => {
    if (!attemptId || submitLock.current) return;
    submitLock.current = true;
    setSubmitting(true);
    setError("");
    try {
      await Promise.all(saveQueues.current.values());
      if (failedSaveQuestions.current.size > 0) {
        throw new Error("Retry failed answer saves before submitting your attempt.");
      }
      const result = await studentApi.submit(attemptId);
      goToResult(result);
    } catch (requestError) {
      if (isFinalizedConflict(requestError)) {
        try {
          goToResult(await studentApi.attempt(attemptId));
        } catch (resultError) {
          setError(getApiErrorMessage(resultError));
          submitLock.current = false;
        }
      } else {
        setError(getApiErrorMessage(requestError));
        submitLock.current = false;
      }
    } finally {
      setSubmitting(false);
      setShowConfirm(false);
    }
  }, [attemptId, goToResult]);

  useEffect(() => {
    if (attempt && expired && !submitting && !submitLock.current && !autoSubmitTriggered.current) {
      autoSubmitTriggered.current = true;
      void submitAttempt();
    }
  }, [attempt, expired, submitting, submitAttempt]);

  const saveAnswer = (questionId: UUID, optionId: UUID | null, retryAfterExpiry = false) => {
    if (!attemptId || (expired && !retryAfterExpiry) || submitting) return;
    setAnswers((current) => ({ ...current, [questionId]: optionId }));
    setSaveStates((current) => ({ ...current, [questionId]: "saving" }));
    const previous = saveQueues.current.get(questionId) ?? Promise.resolve();
    const request = previous
      .catch(() => undefined)
      .then(() => studentApi.saveAnswer(attemptId, questionId, optionId))
      .then(() => {
        failedSaveQuestions.current.delete(questionId);
        setSaveStates((current) => ({ ...current, [questionId]: "saved" }));
        if (failedSaveQuestions.current.size === 0) setError("");
        if (expired && failedSaveQuestions.current.size === 0) {
          void submitAttempt();
        }
      })
      .catch((requestError: unknown) => {
        failedSaveQuestions.current.add(questionId);
        setSaveStates((current) => ({ ...current, [questionId]: "error" }));
        setError(getApiErrorMessage(requestError));
        if (isFinalizedConflict(requestError)) {
          void studentApi
            .attempt(attemptId)
            .then(goToResult)
            .catch((resultError: unknown) => setError(getApiErrorMessage(resultError)));
        }
      })
      .finally(() => {
        if (saveQueues.current.get(questionId) === request) {
          saveQueues.current.delete(questionId);
        }
      });
    saveQueues.current.set(questionId, request);
  };

  if (loading) {
    return <p className="py-8 text-sm text-slate-400">Synchronizing your attempt…</p>;
  }
  if (!attempt || !currentQuestion) {
    return (
      <div className="max-w-2xl">
        {error && <Alert>{error}</Alert>}
        <EmptyState title="Attempt unavailable" description="Return to your quiz details and reopen the assessment." />
        <Link className="button-secondary mt-5" to="/student/quizzes">Browse quizzes</Link>
      </div>
    );
  }

  return (
    <>
      <div className="mb-6 flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <Link className="mb-3 inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-cyan-200" to={`/student/quizzes/${attempt.quiz_id}`}>
            <ArrowLeft size={13} /> Quiz details
          </Link>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-300">Assessment in progress</p>
          <h1 className="mt-2 text-2xl font-semibold text-white">{attempt.title}</h1>
          <p className="mt-2 text-sm text-slate-500">
            Question {currentIndex + 1} of {questions.length} · {answeredCount} answered
          </p>
        </div>
        <div className={`flex items-center gap-3 rounded-2xl border px-4 py-3 ${remainingMs < 60_000 ? "border-rose-400/30 bg-rose-400/10 text-rose-200" : "border-white/10 bg-white/[0.03] text-slate-100"}`}>
          <Clock3 size={18} />
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[0.16em] opacity-60">Time remaining</p>
            <p aria-live="polite" className="font-mono text-xl font-semibold">{formatClock(remainingMs)}</p>
          </div>
          {submitting && <LoaderCircle className="animate-spin" size={16} />}
        </div>
      </div>

      {error && (
        <Alert>
          <span className="flex flex-wrap items-center justify-between gap-3">
            <span>{error}</span>
            {expired && !submitting && (
              <button className="table-action" onClick={() => void submitAttempt()}>
                <RotateCcw size={13} /> Retry submit
              </button>
            )}
          </span>
        </Alert>
      )}
      {expired && !submitting && (
        <Alert tone="info">Time is up. Your attempt is locked while the result is being finalized.</Alert>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_290px]">
        <section className="panel p-5 md:p-7">
          <div className="flex items-start justify-between gap-4">
            <div>
              <span className="text-xs font-semibold uppercase tracking-wide text-cyan-300">
                Question {currentIndex + 1}
              </span>
              <h2 className="mt-3 text-xl font-semibold leading-8 text-white">
                {currentQuestion.question_text}
              </h2>
            </div>
            <span className="shrink-0 rounded-lg bg-white/[0.05] px-2.5 py-1.5 text-xs text-slate-400">
              {currentQuestion.marks} pts
            </span>
          </div>
          <div className="mt-7 space-y-3">
            {currentQuestion.options.map((option, index) => {
              const selected = currentSelection === option.id;
              return (
                <button
                  className={`flex w-full items-center gap-3 rounded-xl border p-4 text-left transition ${
                    selected
                      ? "border-cyan-300/40 bg-cyan-300/[0.08] text-white"
                      : "border-white/[0.08] bg-slate-950/30 text-slate-300 hover:border-white/15 hover:bg-white/[0.03]"
                  }`}
                  disabled={expired || submitting}
                  key={option.id}
                  onClick={() => saveAnswer(currentQuestion.id, selected ? null : option.id)}
                  type="button"
                >
                  <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg border text-xs font-semibold ${
                    selected ? "border-cyan-300/40 bg-cyan-300 text-slate-950" : "border-white/10 bg-white/[0.03] text-slate-500"
                  }`}>
                    {selected ? <Check size={15} /> : String.fromCharCode(65 + index)}
                  </span>
                  <span className="text-sm leading-6">{option.option_text}</span>
                </button>
              );
            })}
          </div>
          <div className="mt-5 flex min-h-6 items-center justify-between">
            <div className="text-xs">
              {saveStates[currentQuestion.id] === "saving" && <span className="text-amber-200">Saving answer…</span>}
              {saveStates[currentQuestion.id] === "saved" && <span className="text-emerald-300">Answer saved</span>}
              {saveStates[currentQuestion.id] === "error" && (
                <button
                  className="text-rose-300 underline underline-offset-2"
                  onClick={() => saveAnswer(currentQuestion.id, currentSelection, true)}
                  type="button"
                >
                  Save failed · Retry
                </button>
              )}
              {saveStates[currentQuestion.id] === undefined && currentSelection !== null && (
                <span className="text-emerald-300">Saved answer restored</span>
              )}
            </div>
            {currentSelection !== null && !expired && (
              <button className="table-action" onClick={() => saveAnswer(currentQuestion.id, null)} type="button">
                <X size={13} /> Clear choice
              </button>
            )}
          </div>
          <div className="mt-7 flex items-center justify-between border-t border-white/[0.07] pt-5">
            <button className="button-secondary" disabled={currentIndex === 0 || expired || submitting} onClick={() => setCurrentIndex((index) => index - 1)}>
              <ArrowLeft size={15} /> Previous
            </button>
            {currentIndex < questions.length - 1 ? (
              <button className="button-primary" disabled={expired || submitting} onClick={() => setCurrentIndex((index) => index + 1)}>
                Next question <ArrowRight size={15} />
              </button>
            ) : (
              <button className="button-primary" disabled={expired || submitting} onClick={() => setShowConfirm(true)}>
                <Send size={15} /> Review and submit
              </button>
            )}
          </div>
        </section>

        <aside className="panel h-fit p-5">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-white">Question navigator</h3>
            <StatusPill status={`${answeredCount} / ${questions.length}`} />
          </div>
          <p className="mt-1 text-xs text-slate-500">Saved answers stay with this attempt.</p>
          <div className="mt-5 grid grid-cols-5 gap-2">
            {questions.map((question, index) => {
              const answered = answers[question.id] !== null && answers[question.id] !== undefined;
              const active = currentIndex === index;
              return (
                <button
                  aria-label={`Go to question ${index + 1}${answered ? ", answered" : ", unanswered"}`}
                  className={`relative grid h-10 place-items-center rounded-xl border text-xs font-semibold transition ${
                    active
                      ? "border-cyan-300 bg-cyan-300 text-slate-950"
                      : answered
                        ? "border-emerald-300/20 bg-emerald-300/10 text-emerald-200"
                        : "border-white/[0.08] bg-white/[0.025] text-slate-500 hover:bg-white/[0.07]"
                  }`}
                  key={question.id}
                  onClick={() => setCurrentIndex(index)}
                  type="button"
                >
                  {index + 1}
                  {saveStates[question.id] === "saving" && (
                    <span className="absolute -right-1 -top-1 h-2.5 w-2.5 animate-pulse rounded-full bg-amber-300" />
                  )}
                  {saveStates[question.id] === "error" && (
                    <span className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-rose-400" />
                  )}
                </button>
              );
            })}
          </div>
          <div className="mt-5 flex flex-wrap gap-3 text-[10px] text-slate-500">
            <span className="inline-flex items-center gap-1.5"><i className="h-2 w-2 rounded-full bg-emerald-300" /> Answered</span>
            <span className="inline-flex items-center gap-1.5"><i className="h-2 w-2 rounded-full bg-slate-600" /> Unanswered</span>
          </div>
          <button className="button-secondary mt-6 w-full" disabled={expired || submitting} onClick={() => setShowConfirm(true)}>
            <Flag size={14} /> Finish attempt
          </button>
        </aside>
      </div>

      {showConfirm && (
        <Modal title="Ready to submit?" onClose={() => setShowConfirm(false)}>
          <p className="text-sm leading-6 text-slate-400">
            You have answered <strong className="text-white">{answeredCount}</strong> of{" "}
            <strong className="text-white">{questions.length}</strong> questions.{" "}
            {unansweredCount > 0
              ? `${unansweredCount} question${unansweredCount === 1 ? " is" : "s are"} unanswered and will be graded as such.`
              : "All questions have an answer."}
          </p>
          <div className="mt-4 rounded-xl bg-white/[0.04] p-4 text-xs text-slate-400">
            Your saved answers and this quiz version will be used to calculate the result.
          </div>
          <div className="mt-6 flex justify-end gap-2">
            <button className="button-secondary" disabled={submitting} onClick={() => setShowConfirm(false)}>Keep working</button>
            <button className="button-primary" disabled={submitting} onClick={() => void submitAttempt()}>
              {submitting ? "Submitting…" : "Submit attempt"}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

function formatClock(milliseconds: number) {
  const totalSeconds = Math.ceil(milliseconds / 1000);
  const minutes = Math.floor(totalSeconds / 60).toString().padStart(2, "0");
  const seconds = (totalSeconds % 60).toString().padStart(2, "0");
  return `${minutes}:${seconds}`;
}

function isFinalizedConflict(error: unknown) {
  return (
    typeof error === "object" &&
    error !== null &&
    "response" in error &&
    typeof error.response === "object" &&
    error.response !== null &&
    "status" in error.response &&
    (error.response.status === 409 || error.response.status === 410)
  );
}
