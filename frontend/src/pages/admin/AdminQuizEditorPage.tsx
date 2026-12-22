import { ArrowLeft, CalendarClock, LockKeyhole, Plus, Send, UnlockKeyhole, Upload } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { adminApi, getApiErrorMessage } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { QuestionEditor } from "../../components/QuestionEditor";
import { PageHeading, StatusPill } from "../../components/Primitives";
import type {
  Category,
  Difficulty,
  QuestionAdmin,
  QuestionImportReport,
  QuestionInput,
  QuestionUpdate,
  QuizAdmin,
  QuizInput,
  QuizStatus,
} from "../../types/api";
import { localDateTimeToUtc, toLocalDateTimeInput } from "../../utils/datetime";

interface QuizFormState {
  title: string;
  description: string;
  category_id: string;
  difficulty: Difficulty;
  duration_minutes: number;
  passing_percentage: number;
  negative_mark_penalty: number;
  max_attempts: number;
  thumbnail_url: string;
  starts_at: string;
  ends_at: string;
}

const EMPTY_FORM: QuizFormState = {
  title: "",
  description: "",
  category_id: "",
  difficulty: "MEDIUM",
  duration_minutes: 20,
  passing_percentage: 70,
  negative_mark_penalty: 0,
  max_attempts: 1,
  thumbnail_url: "",
  starts_at: "",
  ends_at: "",
};

function fromQuiz(quiz: QuizAdmin): QuizFormState {
  return {
    title: quiz.title,
    description: quiz.description ?? "",
    category_id: quiz.category_id,
    difficulty: quiz.difficulty,
    duration_minutes: quiz.duration_minutes,
    passing_percentage: quiz.passing_percentage,
    negative_mark_penalty: quiz.negative_mark_penalty,
    max_attempts: quiz.max_attempts,
    thumbnail_url: quiz.thumbnail_url ?? "",
    starts_at: toLocalDateTimeInput(quiz.starts_at),
    ends_at: toLocalDateTimeInput(quiz.ends_at),
  };
}

export function AdminQuizEditorPage() {
  const { quizId } = useParams();
  const navigate = useNavigate();
  const isNew = !quizId || quizId === "new";
  const [quiz, setQuiz] = useState<QuizAdmin | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [form, setForm] = useState(EMPTY_FORM);
  const [error, setError] = useState("");
  const [questionError, setQuestionError] = useState("");
  const [loading, setLoading] = useState(!isNew);
  const [saving, setSaving] = useState(false);
  const [statusBusy, setStatusBusy] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importBusy, setImportBusy] = useState(false);
  const [importReport, setImportReport] = useState<QuestionImportReport | null>(null);
  const locked = quiz?.status === "PUBLISHED";

  const loadQuiz = useCallback(async () => {
    if (isNew || !quizId) return;
    try {
      const response = await adminApi.quiz(quizId);
      setQuiz(response);
      setForm(fromQuiz(response));
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, [isNew, quizId]);

  useEffect(() => {
    adminApi
      .categories()
      .then(setCategories)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
  }, []);

  useEffect(() => {
    if (isNew) return;
    const timer = window.setTimeout(() => void loadQuiz(), 0);
    return () => window.clearTimeout(timer);
  }, [isNew, loadQuiz]);

  const payload = (): QuizInput => ({
    title: form.title.trim(),
    description: form.description.trim() || null,
    category_id: form.category_id,
    difficulty: form.difficulty,
    duration_minutes: Number(form.duration_minutes),
    passing_percentage: Number(form.passing_percentage),
    negative_mark_penalty: Number(form.negative_mark_penalty),
    max_attempts: Number(form.max_attempts),
    thumbnail_url: form.thumbnail_url.trim() || null,
    starts_at: localDateTimeToUtc(form.starts_at),
    ends_at: localDateTimeToUtc(form.ends_at),
  });

  const saveMetadata = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      if (isNew) {
        const created = await adminApi.createQuiz(payload());
        navigate(`/admin/quizzes/${created.id}`, { replace: true });
      } else if (quizId) {
        const updated = await adminApi.updateQuiz(quizId, payload());
        setQuiz(updated);
        setForm(fromQuiz(updated));
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setSaving(false);
    }
  };

  const updateStatus = async () => {
    if (!quiz) return;
    const nextStatus: QuizStatus = quiz.status === "PUBLISHED" ? "UNPUBLISHED" : "PUBLISHED";
    if (nextStatus === "PUBLISHED" && quiz.question_count === 0) {
      setError("Add at least one valid question before publishing this quiz.");
      return;
    }
    setStatusBusy(true);
    setError("");
    try {
      const updated = await adminApi.setQuizStatus(quiz.id, nextStatus);
      setQuiz(updated);
      setForm(fromQuiz(updated));
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setStatusBusy(false);
    }
  };

  const saveQuestion = async (
    question: QuestionAdmin | null,
    draft: QuestionInput | QuestionUpdate,
  ) => {
    if (!quiz) return;
    setQuestionError("");
    try {
      if (question) {
        const update: QuestionUpdate = {
          question_text: draft.question_text,
          marks: draft.marks,
          explanation: draft.explanation,
          difficulty: draft.difficulty,
          options: draft.options.map((option) => ({
            ...("id" in option ? { id: option.id } : {}),
            option_text: option.option_text,
            is_correct: option.is_correct,
          })),
        };
        await adminApi.updateQuestion(question.id, update);
      } else {
        const create: QuestionInput = {
          question_text: draft.question_text,
          marks: draft.marks,
          explanation: draft.explanation,
          difficulty: draft.difficulty,
          options: draft.options.map(({ option_text, is_correct }) => ({
            option_text,
            is_correct,
          })),
        };
        await adminApi.createQuestion(quiz.id, create);
      }
      await loadQuiz();
    } catch (requestError) {
      setQuestionError(getApiErrorMessage(requestError));
    }
  };

  const deleteQuestion = async (question: QuestionAdmin) => {
    if (!window.confirm("Delete this question?")) return;
    setQuestionError("");
    try {
      await adminApi.deleteQuestion(question.id);
      await loadQuiz();
    } catch (requestError) {
      setQuestionError(getApiErrorMessage(requestError));
    }
  };

  const uploadQuestions = async () => {
    if (!quiz || !importFile) return;
    setImportBusy(true);
    setQuestionError("");
    try {
      const report = await adminApi.importQuestions(quiz.id, importFile);
      setImportReport(report);
      await loadQuiz();
    } catch (requestError) {
      setQuestionError(getApiErrorMessage(requestError));
    } finally {
      setImportBusy(false);
    }
  };

  if (loading) return <p className="py-8 text-sm text-slate-400">Loading quiz editor…</p>;

  return (
    <>
      <PageHeading
        eyebrow={isNew ? "Assessment setup" : "Quiz lifecycle"}
        title={isNew ? "Create a quiz" : quiz?.title ?? "Quiz editor"}
        description="Configure assessment rules and maintain a single-correct-answer question bank."
        action={
          <Link className="button-secondary" to="/admin/quizzes">
            <ArrowLeft size={15} /> Back to quizzes
          </Link>
        }
      />
      {error && <Alert>{error}</Alert>}
      {quiz && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-white/[0.03] px-4 py-3">
          <div className="flex items-center gap-3">
            <StatusPill status={quiz.status} />
            <span className="text-xs text-slate-400">{quiz.question_count} questions · {quiz.total_marks} total marks</span>
          </div>
          <button className={locked ? "button-secondary" : "button-primary"} disabled={statusBusy} onClick={() => void updateStatus()}>
            {locked ? <UnlockKeyhole size={15} /> : <Send size={15} />}
            {statusBusy ? "Updating…" : locked ? "Unpublish to edit" : "Publish quiz"}
          </button>
        </div>
      )}
      {locked && (
        <Alert tone="info">
          <span className="inline-flex items-start gap-2">
            <LockKeyhole className="mt-0.5 shrink-0" size={16} />
            <span>
              This quiz is published and read-only. Unpublish it before changing settings or questions.
              Active student attempts remain tied to their original immutable quiz snapshot.
            </span>
          </span>
        </Alert>
      )}
      {quiz?.status === "UNPUBLISHED" && (
        <Alert tone="info">You can edit this quiz while it is unpublished. Publish it again when the update is ready.</Alert>
      )}

      <form className="panel space-y-5 p-5 md:p-6" onSubmit={(event) => void saveMetadata(event)}>
        <div className="flex items-center gap-2">
          <CalendarClock className="text-cyan-300" size={17} />
          <h3 className="font-semibold text-white">Assessment settings</h3>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="field-label md:col-span-2">
            Quiz title
            <input className="input-control" disabled={locked} maxLength={200} onChange={(event) => setForm((value) => ({ ...value, title: event.target.value }))} required value={form.title} />
          </label>
          <label className="field-label md:col-span-2">
            Description
            <textarea className="input-control min-h-24 resize-y" disabled={locked} maxLength={10000} onChange={(event) => setForm((value) => ({ ...value, description: event.target.value }))} value={form.description} />
          </label>
          <label className="field-label">
            Category
            <select className="input-control" disabled={locked} onChange={(event) => setForm((value) => ({ ...value, category_id: event.target.value }))} required value={form.category_id}>
              <option value="">Choose a category</option>
              {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
            </select>
          </label>
          <label className="field-label">
            Difficulty
            <select className="input-control" disabled={locked} onChange={(event) => setForm((value) => ({ ...value, difficulty: event.target.value as Difficulty }))} value={form.difficulty}>
              <option value="EASY">Easy</option>
              <option value="MEDIUM">Medium</option>
              <option value="HARD">Hard</option>
            </select>
          </label>
          <label className="field-label">
            Duration (minutes)
            <input className="input-control" disabled={locked} min={1} onChange={(event) => setForm((value) => ({ ...value, duration_minutes: Number(event.target.value) }))} required type="number" value={form.duration_minutes} />
          </label>
          <label className="field-label">
            Maximum attempts
            <input className="input-control" disabled={locked} min={1} onChange={(event) => setForm((value) => ({ ...value, max_attempts: Number(event.target.value) }))} required type="number" value={form.max_attempts} />
          </label>
          <label className="field-label">
            Passing score (%)
            <input className="input-control" disabled={locked} max={100} min={0} onChange={(event) => setForm((value) => ({ ...value, passing_percentage: Number(event.target.value) }))} required step="0.01" type="number" value={form.passing_percentage} />
          </label>
          <label className="field-label">
            Negative mark per wrong answer
            <input className="input-control" disabled={locked} min={0} onChange={(event) => setForm((value) => ({ ...value, negative_mark_penalty: Number(event.target.value) }))} required step="0.01" type="number" value={form.negative_mark_penalty} />
          </label>
          <label className="field-label">
            Thumbnail URL
            <input className="input-control" disabled={locked} onChange={(event) => setForm((value) => ({ ...value, thumbnail_url: event.target.value }))} type="url" value={form.thumbnail_url} />
          </label>
          <label className="field-label">
            Opens at <span className="font-normal text-slate-500">(your local time)</span>
            <input className="input-control" disabled={locked} onChange={(event) => setForm((value) => ({ ...value, starts_at: event.target.value }))} type="datetime-local" value={form.starts_at} />
          </label>
          <label className="field-label">
            Closes at <span className="font-normal text-slate-500">(your local time)</span>
            <input className="input-control" disabled={locked} onChange={(event) => setForm((value) => ({ ...value, ends_at: event.target.value }))} type="datetime-local" value={form.ends_at} />
          </label>
        </div>
        <p className="text-xs text-slate-500">
          Schedule values are converted to explicit UTC timestamps before they are sent to the API.
        </p>
        {!locked && (
          <div className="flex justify-end">
            <button className="button-primary" disabled={saving || !form.category_id} type="submit">
              {saving ? "Saving…" : isNew ? "Create draft" : "Save settings"}
            </button>
          </div>
        )}
      </form>

      {!isNew && quiz && (
        <section className="mt-6 space-y-4">
          <div className="panel p-5">
            <div className="mb-3 flex items-center gap-2">
              <Upload className="text-cyan-300" size={17} />
              <h3 className="font-semibold text-white">Bulk Import (CSV / XLSX)</h3>
            </div>
            <p className="mb-3 text-xs text-slate-400">
              Template headers: question_text, marks, difficulty, option_a, option_b, correct_option; optional explanation, option_c, option_d.
            </p>
            <a
              className="mb-3 inline-block text-xs text-cyan-300 underline"
              download="question-import-template.csv"
              href={"data:text/csv;charset=utf-8," + encodeURIComponent("question_text,marks,difficulty,explanation,option_a,option_b,option_c,option_d,correct_option\n")}
            >
              Download CSV template
            </a>
            <div className="flex flex-wrap items-center gap-3">
              <input
                accept=".csv,.xlsx"
                className="text-xs text-slate-300"
                disabled={locked}
                onChange={(event) => setImportFile(event.target.files?.[0] ?? null)}
                type="file"
              />
              <button className="button-primary" disabled={locked || importBusy || !importFile} onClick={() => void uploadQuestions()} type="button">
                {importBusy ? "Importing…" : "Upload"}
              </button>
            </div>
            {importReport && (
              <div className="mt-4 space-y-2 text-sm">
                <p className="text-slate-300">
                  Imported {importReport.imported_count} · Skipped {importReport.skipped_count} · Blank rows {importReport.blank_rows_skipped}
                </p>
                {importReport.errors.length > 0 && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead><tr className="text-slate-400"><th className="py-1 pr-4">Row</th><th>Error</th></tr></thead>
                      <tbody>
                        {importReport.errors.map((rowError) => (
                          <tr className="border-t border-white/10" key={rowError.row_number}>
                            <td className="py-1 pr-4">{rowError.row_number}</td><td>{rowError.error}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h3 className="text-lg font-semibold text-white">Questions and options</h3>
              <p className="mt-1 text-sm text-slate-500">Every question requires at least two options and exactly one correct answer.</p>
            </div>
            <span className="rounded-full bg-white/[0.04] px-3 py-1.5 text-xs text-slate-400">{quiz.question_count} total</span>
          </div>
          {questionError && <Alert>{questionError}</Alert>}
          {quiz.questions.map((question) => (
            <QuestionEditor
              error={questionError}
              initial={question}
              key={question.id}
              locked={Boolean(locked)}
              onDelete={() => deleteQuestion(question)}
              onSave={(draft) => saveQuestion(question, draft)}
            />
          ))}
          {!locked && (
            <div className="panel p-5">
              <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-white">
                <Plus className="text-cyan-300" size={17} /> Add a question
              </div>
              <QuestionEditor
                error={questionError}
                initial={null}
                locked={false}
                onSave={(draft) => saveQuestion(null, draft)}
              />
            </div>
          )}
          {locked && <p className="text-xs text-slate-500">Unpublish this quiz to edit its question bank.</p>}
        </section>
      )}
    </>
  );
}
