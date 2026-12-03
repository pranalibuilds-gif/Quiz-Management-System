import { BookOpenCheck, Plus, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { adminApi, getApiErrorMessage } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading, StatusPill } from "../../components/Primitives";
import type { QuizAdmin, QuizStatus } from "../../types/api";

export function AdminQuizzesPage() {
  const [quizzes, setQuizzes] = useState<QuizAdmin[]>([]);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    try {
      setQuizzes(await adminApi.quizzes());
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, []);

  const visibleQuizzes = useMemo(
    () => quizzes.filter((quiz) => quiz.title.toLowerCase().includes(search.toLowerCase().trim())),
    [quizzes, search],
  );

  const changeStatus = async (quiz: QuizAdmin) => {
    const nextStatus: QuizStatus = quiz.status === "PUBLISHED" ? "UNPUBLISHED" : "PUBLISHED";
    setError("");
    try {
      const updated = await adminApi.setQuizStatus(quiz.id, nextStatus);
      setQuizzes((current) => current.map((item) => (item.id === quiz.id ? updated : item)));
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  };

  const remove = async (quiz: QuizAdmin) => {
    if (!window.confirm(`Delete "${quiz.title}"?`)) return;
    setError("");
    try {
      await adminApi.deleteQuiz(quiz.id);
      setQuizzes((current) => current.filter((item) => item.id !== quiz.id));
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  };

  return (
    <>
      <PageHeading
        eyebrow="Assessment library"
        title="Quizzes"
        description="Build assessments, control their lifecycle, and schedule access windows."
        action={
          <Link className="button-primary" to="/admin/quizzes/new">
            <Plus size={16} /> New quiz
          </Link>
        }
      />
      {error && <Alert>{error}</Alert>}
      <section className="panel overflow-hidden">
        <div className="border-b border-white/[0.07] p-4">
          <label className="relative block max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
            <input
              className="input-control pl-10"
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Find a quiz"
              value={search}
            />
          </label>
        </div>
        {loading ? (
          <p className="p-8 text-sm text-slate-400">Loading quizzes…</p>
        ) : visibleQuizzes.length ? (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[920px]">
              <thead>
                <tr><th>Assessment</th><th>Category</th><th>Questions</th><th>Schedule</th><th>Status</th><th className="text-right">Actions</th></tr>
              </thead>
              <tbody>
                {visibleQuizzes.map((quiz) => (
                  <tr key={quiz.id}>
                    <td>
                      <div className="flex items-center gap-3">
                        <div className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-400/10 text-indigo-200">
                          <BookOpenCheck size={17} />
                        </div>
                        <div>
                          <p className="font-medium text-white">{quiz.title}</p>
                          <p className="mt-1 text-xs text-slate-500">{quiz.duration_minutes} min · {quiz.difficulty.toLowerCase()}</p>
                        </div>
                      </div>
                    </td>
                    <td>{quiz.category_name}</td>
                    <td>{quiz.question_count}</td>
                    <td className="text-xs text-slate-400">
                      {quiz.starts_at ? new Date(quiz.starts_at).toLocaleString() : "Open schedule"}
                    </td>
                    <td><StatusPill status={quiz.status} /></td>
                    <td>
                      <div className="flex justify-end gap-2">
                        <Link className="table-action" to={`/admin/quizzes/${quiz.id}`}>Edit</Link>
                        <button className="table-action" onClick={() => void changeStatus(quiz)}>
                          {quiz.status === "PUBLISHED" ? "Unpublish" : "Publish"}
                        </button>
                        <button className="table-action text-rose-200" disabled={quiz.status === "PUBLISHED"} onClick={() => void remove(quiz)}>
                          Delete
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
            <EmptyState title="No quizzes found" description="Create an assessment or adjust your search." />
          </div>
        )}
      </section>
    </>
  );
}
