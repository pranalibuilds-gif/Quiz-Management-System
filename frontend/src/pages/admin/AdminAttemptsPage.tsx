import { ClipboardList, Eye, Filter } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { adminApi, getApiErrorMessage } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, Modal, PageHeading, StatusPill } from "../../components/Primitives";
import { formatDateTime } from "../../utils/datetime";
import type { AdminAttempt, AdminAttemptPage, AttemptReview, AttemptStatus, UUID } from "../../types/api";

const PAGE_SIZE = 20;

export function AdminAttemptsPage() {
  const [result, setResult] = useState<AdminAttemptPage | null>(null);
  const [selected, setSelected] = useState<{ row: AdminAttempt; review: AttemptReview } | null>(null);
  const [quizId, setQuizId] = useState("");
  const [userId, setUserId] = useState("");
  const [status, setStatus] = useState<"" | AttemptStatus>("");
  const [passed, setPassed] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revoking, setRevoking] = useState(false);
  const [revokeReason, setRevokeReason] = useState("");

  const load = useCallback(async (targetPage = page) => {
    setError("");
    try {
      setResult(
        await adminApi.attempts({
          page: targetPage,
          page_size: PAGE_SIZE,
          quiz_id: (quizId.trim() || undefined) as UUID | undefined,
          user_id: (userId.trim() || undefined) as UUID | undefined,
          status: status || undefined,
          passed: passed ? passed === "true" : undefined,
        }),
      );
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, [page, passed, quizId, status, userId]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const applyFilters = (event: FormEvent) => {
    event.preventDefault();
    setLoading(true);
    if (page === 1) void load(1);
    else setPage(1);
  };

  const openReview = async (row: AdminAttempt) => {
    setError("");
    try {
      setSelected({ row, review: await adminApi.attempt(row.attempt_id) });
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  };

  const revokeSelectedCertificate = async () => {
    const certificateId = selected?.review.certificate_id;
    if (!certificateId) return;
    setRevoking(true);
    setError("");
    try {
      const certificate = await adminApi.revokeCertificate(certificateId, revokeReason.trim());
      setSelected((current) =>
        current
          ? {
              ...current,
              review: {
                ...current.review,
                certificate_status: certificate.status,
              },
            }
          : current,
      );
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setRevoking(false);
    }
  };

  return (
    <>
      <PageHeading
        eyebrow="Assessment integrity"
        title="Attempt audit"
        description="Filter finalized and in-progress attempts, then inspect the graded snapshot for any student."
      />
      {error && <Alert>{error}</Alert>}
      <section className="panel mb-5 p-4">
        <form className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1fr_1fr_190px_150px_auto]" onSubmit={applyFilters}>
          <label className="field-label">
            Quiz ID
            <input className="input-control font-mono text-xs" onChange={(event) => setQuizId(event.target.value)} placeholder="Optional quiz UUID" value={quizId} />
          </label>
          <label className="field-label">
            Student ID
            <input className="input-control font-mono text-xs" onChange={(event) => setUserId(event.target.value)} placeholder="Optional student UUID" value={userId} />
          </label>
          <label className="field-label">
            Status
            <select className="input-control" onChange={(event) => setStatus(event.target.value as "" | AttemptStatus)} value={status}>
              <option value="">All statuses</option>
              <option value="IN_PROGRESS">In progress</option>
              <option value="COMPLETED">Completed</option>
              <option value="EXPIRED">Expired</option>
            </select>
          </label>
          <label className="field-label">
            Outcome
            <select className="input-control" onChange={(event) => setPassed(event.target.value)} value={passed}>
              <option value="">All outcomes</option>
              <option value="true">Passed</option>
              <option value="false">Failed</option>
            </select>
          </label>
          <button className="button-primary self-end" type="submit"><Filter size={15} /> Apply filters</button>
        </form>
      </section>

      <section className="panel overflow-hidden">
        {loading ? (
          <p className="p-8 text-sm text-slate-400">Loading attempt records…</p>
        ) : result?.items.length ? (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[1050px]">
              <thead>
                <tr><th>Student</th><th>Quiz</th><th>Status</th><th>Score</th><th>Outcome</th><th>Finalized</th><th className="text-right">Review</th></tr>
              </thead>
              <tbody>
                {result.items.map((attempt) => (
                  <tr key={attempt.attempt_id}>
                    <td>
                      <p className="font-medium text-white">{attempt.user_name}</p>
                      <p className="mt-1 text-xs text-slate-500">{attempt.user_email}</p>
                    </td>
                    <td>
                      <p className="max-w-64 truncate font-medium text-slate-200">{attempt.title}</p>
                      <p className="mt-1 font-mono text-[10px] text-slate-600">{attempt.quiz_id.slice(0, 8)}…</p>
                    </td>
                    <td><StatusPill status={attempt.status} /></td>
                    <td>{attempt.percentage === null ? "—" : `${Number(attempt.percentage).toFixed(1)}%`}</td>
                    <td>
                      {attempt.passed === null ? "—" : (
                        <span className={attempt.passed ? "text-emerald-300" : "text-rose-300"}>
                          {attempt.passed ? "Passed" : "Failed"}
                        </span>
                      )}
                    </td>
                    <td className="text-xs">{formatDateTime(attempt.finalized_at)}</td>
                    <td>
                      <div className="flex justify-end">
                        <button className="table-action" onClick={() => void openReview(attempt)}>
                          <Eye size={14} /> Review
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-5">
            <EmptyState title="No attempts match these filters" description="Try widening the selected filters." />
          </div>
        )}
        <div className="flex items-center justify-between border-t border-white/[0.07] px-4 py-3 text-xs text-slate-500">
          <span>{result ? `${result.total.toLocaleString()} matching records · page ${result.page}` : "No records"}</span>
          <div className="flex gap-2">
            <button className="table-action" disabled={page <= 1} onClick={() => { setLoading(true); setPage((value) => value - 1); }}>Previous</button>
            <button className="table-action" disabled={!result || page * PAGE_SIZE >= result.total} onClick={() => { setLoading(true); setPage((value) => value + 1); }}>Next</button>
          </div>
        </div>
      </section>

      {selected && (
        <Modal title="Graded attempt review" onClose={() => setSelected(null)}>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-semibold text-white">{selected.row.title}</p>
              <p className="mt-1 text-sm text-slate-400">{selected.row.user_name} · {selected.row.user_email}</p>
            </div>
            {selected.review.certificate_id && selected.review.certificate_status === "VALID" && (
              <div className="mb-4 flex flex-wrap items-end gap-3 rounded-xl border border-amber-300/10 bg-amber-300/[0.03] p-3">
                <label className="field-label min-w-56 flex-1">
                  Revocation reason (optional)
                  <input
                    className="input-control"
                    maxLength={500}
                    onChange={(event) => setRevokeReason(event.target.value)}
                    value={revokeReason}
                  />
                </label>
                <button
                  className="button-secondary"
                  disabled={revoking}
                  onClick={() => void revokeSelectedCertificate()}
                  type="button"
                >
                  {revoking ? "Revoking…" : "Revoke certificate"}
                </button>
              </div>
            )}
            <div className="flex items-center gap-2">
              <StatusPill status={selected.review.status} />
              <span className="rounded-lg bg-white/[0.05] px-3 py-2 text-sm font-semibold text-white">
                {selected.review.percentage === null ? "Not graded" : `${Number(selected.review.percentage).toFixed(1)}%`}
              </span>
            </div>
          </div>
          {selected.review.questions.length ? (
            <div className="max-h-[65vh] space-y-4 overflow-auto pr-1">
              {selected.review.questions.map((question, index) => (
                <article className="rounded-2xl border border-white/[0.08] bg-slate-950/40 p-4" key={question.id}>
                  <div className="flex items-start justify-between gap-3">
                    <p className="text-sm font-medium leading-6 text-white">{index + 1}. {question.question_text}</p>
                    <span className={question.is_correct ? "text-xs font-semibold text-emerald-300" : "text-xs font-semibold text-rose-300"}>
                      {question.is_correct ? "Correct" : "Incorrect"} · {question.marks} pts
                    </span>
                  </div>
                  <div className="mt-3 space-y-2">
                    {question.options.map((option) => (
                      <div
                        className={`rounded-lg border px-3 py-2 text-xs ${
                          option.is_correct
                            ? "border-emerald-400/20 bg-emerald-400/[0.06] text-emerald-200"
                            : option.id === question.selected_option_id
                              ? "border-rose-400/20 bg-rose-400/[0.06] text-rose-200"
                              : "border-white/[0.06] text-slate-400"
                        }`}
                        key={option.id}
                      >
                        {option.option_text}
                        {option.is_correct && <span className="ml-2 text-[10px] uppercase tracking-wide">Correct answer</span>}
                        {option.id === question.selected_option_id && <span className="ml-2 text-[10px] uppercase tracking-wide">Selected</span>}
                      </div>
                    ))}
                  </div>
                  {question.explanation && <p className="mt-3 text-xs leading-5 text-slate-400">{question.explanation}</p>}
                </article>
              ))}
            </div>
          ) : (
            <EmptyState title="No question review available" description="This attempt has no question snapshot to display." />
          )}
          <div className="mt-4 flex items-center gap-2 text-xs text-slate-500">
            <ClipboardList size={14} />
            {selected.review.correct_count ?? 0} correct · {selected.review.incorrect_count ?? 0} incorrect · {selected.review.unanswered_count ?? 0} unanswered
          </div>
        </Modal>
      )}
    </>
  );
}
