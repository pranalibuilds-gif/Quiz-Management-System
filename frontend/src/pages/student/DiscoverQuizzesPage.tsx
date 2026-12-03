import { BookOpenCheck, Search, Sparkles } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { getApiErrorMessage, studentApi } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading } from "../../components/Primitives";
import type { Category, Difficulty, QuizStudentList } from "../../types/api";

export function DiscoverQuizzesPage() {
  const [quizzes, setQuizzes] = useState<QuizStudentList[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [search, setSearch] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [difficulty, setDifficulty] = useState<"" | Difficulty>("");
  const [minimum, setMinimum] = useState("");
  const [maximum, setMaximum] = useState("");
  const [sort, setSort] = useState<"newest" | "popularity">("newest");
  const [error, setError] = useState("");

  useEffect(() => {
    studentApi
      .categories()
      .then(setCategories)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      studentApi
        .quizzes({
          search: search.trim() || undefined,
          category_id: categoryId || undefined,
          difficulty: difficulty || undefined,
          min_duration: minimum ? Number(minimum) : undefined,
          max_duration: maximum ? Number(maximum) : undefined,
          sort,
        })
        .then(setQuizzes)
        .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
    }, 250);
    return () => window.clearTimeout(timer);
  }, [search, categoryId, difficulty, minimum, maximum, sort]);

  const visible = useMemo(() => {
    const normalized = search.trim().toLowerCase();
    return quizzes.filter((quiz) => {
      const durationValid =
        (!minimum || quiz.duration_minutes >= Number(minimum)) &&
        (!maximum || quiz.duration_minutes <= Number(maximum));
      const categoryMatches = categories
        .filter((category) => category.id === quiz.category_id)
        .some((category) => category.name.toLowerCase().includes(normalized));
      return (
        durationValid &&
        (!normalized ||
          quiz.title.toLowerCase().includes(normalized) ||
          quiz.category_name.toLowerCase().includes(normalized) ||
          categoryMatches)
      );
    });
  }, [quizzes, search, minimum, maximum, categories]);

  return (
    <>
      <PageHeading
        eyebrow="Discover and practice"
        title="Find your next challenge"
        description="Explore published assessments and choose a quiz that matches your goals."
      />
      {error && <Alert>{error}</Alert>}
      <section className="panel mb-6 p-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-[minmax(240px,1.4fr)_1fr_1fr_130px_130px_170px]">
          <label className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
            <input className="input-control pl-10" onChange={(event) => setSearch(event.target.value)} placeholder="Quiz title or category" value={search} />
          </label>
          <select aria-label="Filter by category" className="input-control" onChange={(event) => setCategoryId(event.target.value)} value={categoryId}>
            <option value="">All categories</option>
            {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
          </select>
          <select aria-label="Filter by difficulty" className="input-control" onChange={(event) => setDifficulty(event.target.value as "" | Difficulty)} value={difficulty}>
            <option value="">All levels</option>
            <option value="EASY">Easy</option>
            <option value="MEDIUM">Medium</option>
            <option value="HARD">Hard</option>
          </select>
          <input aria-label="Minimum duration in minutes" className="input-control" min={1} onChange={(event) => setMinimum(event.target.value)} placeholder="Min minutes" type="number" value={minimum} />
          <input aria-label="Maximum duration in minutes" className="input-control" min={1} onChange={(event) => setMaximum(event.target.value)} placeholder="Max minutes" type="number" value={maximum} />
          <select aria-label="Sort quizzes" className="input-control" onChange={(event) => setSort(event.target.value as "newest" | "popularity")} value={sort}>
            <option value="newest">Newest first</option>
            <option value="popularity">Most popular</option>
          </select>
        </div>
        <p className="mt-3 text-xs text-slate-500">{visible.length} assessments available</p>
      </section>
      {visible.length ? (
        <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {visible.map((quiz) => (
            <article className="panel group flex flex-col overflow-hidden transition hover:-translate-y-0.5 hover:border-cyan-300/20" key={quiz.id}>
              <div className="relative flex h-36 items-end overflow-hidden bg-gradient-to-br from-indigo-500/25 via-cyan-400/10 to-slate-900 p-5">
                {quiz.thumbnail_url && <img alt="" className="absolute inset-0 h-full w-full object-cover opacity-50" src={quiz.thumbnail_url} />}
                <div className="absolute inset-0 bg-gradient-to-t from-slate-950/90 to-transparent" />
                <div className="relative flex w-full items-end justify-between">
                  <span className="rounded-full border border-white/10 bg-slate-950/50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-cyan-100 backdrop-blur">
                    {quiz.category_name}
                  </span>
                  <Sparkles className="text-cyan-200/80" size={18} />
                </div>
              </div>
              <div className="flex flex-1 flex-col p-5">
                <div className="flex items-start gap-3">
                  <div className="rounded-xl bg-cyan-300/10 p-2 text-cyan-200"><BookOpenCheck size={17} /></div>
                  <div className="min-w-0">
                    <h3 className="font-semibold leading-5 text-white">{quiz.title}</h3>
                    <p className="mt-1 text-xs capitalize text-slate-500">{quiz.difficulty.toLowerCase()} level</p>
                  </div>
                </div>
                <p className="mt-4 line-clamp-2 min-h-10 text-sm leading-5 text-slate-400">
                  {quiz.description || "A focused assessment to help you measure your understanding."}
                </p>
                <div className="mt-4 flex flex-wrap gap-2 text-[11px] text-slate-400">
                  <span className="rounded-lg bg-white/[0.04] px-2.5 py-1.5">{quiz.duration_minutes} min</span>
                  <span className="rounded-lg bg-white/[0.04] px-2.5 py-1.5">{quiz.question_count} questions</span>
                  <span className="rounded-lg bg-white/[0.04] px-2.5 py-1.5">Pass {Number(quiz.passing_percentage)}%</span>
                </div>
                <Link className="button-secondary mt-5 w-full group-hover:border-cyan-300/20 group-hover:text-cyan-100" to={`/student/quizzes/${quiz.id}`}>
                  View quiz details
                </Link>
              </div>
            </article>
          ))}
        </section>
      ) : (
        <EmptyState title="No assessments match your filters" description="Try adjusting the category, difficulty, or duration." />
      )}
    </>
  );
}
