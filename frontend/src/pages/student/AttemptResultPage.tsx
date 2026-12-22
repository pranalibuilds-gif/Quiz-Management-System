import { ArrowLeft, ArrowRight, Award, Check, Clock3, Copy, Download, RotateCcw, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { getApiErrorMessage, studentApi } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading, StatusPill } from "../../components/Primitives";
import type { AttemptResult } from "../../types/api";
import { formatDateTime } from "../../utils/datetime";

interface ResultLocationState {
  result?: AttemptResult;
}

export function AttemptResultPage() {
  const { attemptId } = useParams();
  const location = useLocation();
  const state = location.state as ResultLocationState | null;
  const [result, setResult] = useState<AttemptResult | null>(state?.result ?? null);
  const [error, setError] = useState("");
  const [certificateError, setCertificateError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (result || !attemptId) return;
    studentApi
      .attempt(attemptId)
      .then(setResult)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
  }, [attemptId, result]);

  if (error) return <Alert>{error}</Alert>;
  if (!result) return <p className="py-8 text-sm text-slate-400">Loading your result…</p>;

  const passed = result.passed === true;
  const verificationUrl = result.certificate_verification_code
    ? `${window.location.origin}/verify/${result.certificate_verification_code}`
    : "";

  const downloadCertificate = async () => {
    if (!attemptId) return;
    setCertificateError("");
    try {
      const pdf = await studentApi.downloadCertificate(attemptId);
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      link.href = url;
      link.download = `certificate-${attemptId}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (requestError) {
      setCertificateError(getApiErrorMessage(requestError));
    }
  };

  const copyVerificationLink = async () => {
    try {
      await navigator.clipboard.writeText(verificationUrl);
      setCopied(true);
    } catch {
      setCertificateError("Could not copy the verification link. Copy it directly from the address shown.");
    }
  };

  return (
    <>
      <div className={`mb-7 overflow-hidden rounded-3xl border p-6 md:p-8 ${
        passed ? "border-emerald-300/15 bg-gradient-to-br from-emerald-300/[0.1] to-slate-900" : "border-rose-300/15 bg-gradient-to-br from-rose-300/[0.08] to-slate-900"
      }`}>
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <Link className="mb-5 inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white" to="/student/attempts">
              <ArrowLeft size={13} /> Attempt history
            </Link>
            <div className="flex items-center gap-3">
              <div className={`grid h-12 w-12 place-items-center rounded-2xl ${passed ? "bg-emerald-300/15 text-emerald-200" : "bg-rose-300/15 text-rose-200"}`}>
                {passed ? <Award size={23} /> : <RotateCcw size={22} />}
              </div>
              <div>
                <StatusPill status={passed ? "PASSED" : "FAILED"} />
                <h1 className="mt-2 text-2xl font-semibold text-white">{result.title}</h1>
              </div>
            </div>
            <p className="mt-3 text-sm text-slate-400">
              Finalized {formatDateTime(result.finalized_at)}
            </p>
          </div>
          <div className="text-left sm:text-right">
            <p className="text-4xl font-semibold tracking-tight text-white">{Number(result.percentage ?? 0).toFixed(1)}%</p>
            <p className="mt-1 text-sm text-slate-400">{result.score ?? 0} of {result.total_marks} marks</p>
          </div>
        </div>
      </div>

      {passed && result.certificate_status === "VALID" && result.certificate_verification_code && (
        <section className="panel mb-6 p-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-semibold text-white">Your certificate is ready</h2>
              <p className="mt-1 text-xs text-slate-400">Verification code: <span className="font-mono text-slate-200">{result.certificate_verification_code}</span></p>
              <a className="mt-2 inline-block break-all text-xs text-cyan-300 underline" href={verificationUrl}>{verificationUrl}</a>
            </div>
            <div className="flex gap-2">
              <button className="button-secondary" onClick={() => void copyVerificationLink()} type="button">
                <Copy size={15} /> {copied ? "Copied" : "Copy verify link"}
              </button>
              <button className="button-primary" onClick={() => void downloadCertificate()} type="button">
                <Download size={15} /> Download Certificate (PDF)
              </button>
            </div>
          </div>
          {certificateError && <p className="mt-3 text-sm text-rose-300">{certificateError}</p>}
        </section>
      )}
      {passed && result.certificate_status === "REVOKED" && (
        <Alert tone="info">This certificate has been revoked.</Alert>
      )}

      <section className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard icon={<Check size={17} />} label="Correct" value={result.correct_count ?? 0} tone="text-emerald-200" />
        <SummaryCard icon={<X size={17} />} label="Incorrect" value={result.incorrect_count ?? 0} tone="text-rose-200" />
        <SummaryCard icon={<RotateCcw size={17} />} label="Unanswered" value={result.unanswered_count ?? 0} tone="text-amber-200" />
        <SummaryCard icon={<Clock3 size={17} />} label="Time taken" value={formatDuration(result.time_taken_seconds)} tone="text-cyan-200" />
      </section>

      <PageHeading
        eyebrow="Answer review"
        title="Learn from every question"
        description="Review your selection, the correct answer, and any explanation from the quiz author."
        action={<Link className="button-secondary" to="/student/quizzes"><ArrowRight size={15} /> Find another quiz</Link>}
      />
      {result.questions.length ? (
        <section className="space-y-4">
          {result.questions.map((question, index) => (
            <article className="panel p-5 md:p-6" key={question.id}>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Question {index + 1}</p>
                  <h3 className="mt-2 font-semibold leading-6 text-white">{question.question_text}</h3>
                </div>
                <span className={`shrink-0 rounded-lg px-2.5 py-1.5 text-xs font-semibold ${question.is_correct ? "bg-emerald-300/10 text-emerald-200" : "bg-rose-300/10 text-rose-200"}`}>
                  {question.is_correct ? "Correct" : "Incorrect"} · {question.marks} pts
                </span>
              </div>
              <div className="mt-4 grid gap-2">
                {question.options.map((option) => (
                  <div
                    className={`flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${
                      option.is_correct
                        ? "border-emerald-300/20 bg-emerald-300/[0.06] text-emerald-100"
                        : option.id === question.selected_option_id
                          ? "border-rose-300/20 bg-rose-300/[0.05] text-rose-100"
                          : "border-white/[0.06] bg-slate-950/25 text-slate-400"
                    }`}
                    key={option.id}
                  >
                    <span>{option.option_text}</span>
                    <span className="flex shrink-0 items-center gap-2 text-[10px] font-bold uppercase tracking-wide">
                      {option.id === question.selected_option_id && "Your answer"}
                      {option.is_correct && "Correct"}
                    </span>
                  </div>
                ))}
              </div>
              {question.explanation && (
                <div className="mt-4 rounded-xl border border-cyan-300/10 bg-cyan-300/[0.04] p-4">
                  <p className="text-[10px] font-bold uppercase tracking-[0.14em] text-cyan-200">Explanation</p>
                  <p className="mt-2 text-sm leading-6 text-slate-300">{question.explanation}</p>
                </div>
              )}
            </article>
          ))}
        </section>
      ) : (
        <EmptyState title="No question details available" description="This attempt does not include a question review." />
      )}
    </>
  );
}

function SummaryCard({ icon, label, value, tone }: { icon: React.ReactNode; label: string; value: string | number; tone: string }) {
  return (
    <article className="panel flex items-center gap-3 p-4">
      <span className={tone}>{icon}</span>
      <div>
        <p className="text-xs text-slate-500">{label}</p>
        <p className="mt-1 font-semibold text-white">{value}</p>
      </div>
    </article>
  );
}

function formatDuration(seconds: number | null) {
  if (seconds === null) return "—";
  const minutes = Math.floor(seconds / 60);
  const remaining = seconds % 60;
  return minutes ? `${minutes}m ${remaining}s` : `${remaining}s`;
}
