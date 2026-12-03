import { Crown, Medal, Trophy } from "lucide-react";
import { useEffect, useState } from "react";
import { getApiErrorMessage, studentApi } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading } from "../../components/Primitives";
import type { Category, Leaderboard, LeaderboardScope } from "../../types/api";

const scopes: { value: LeaderboardScope; label: string }[] = [
  { value: "OVERALL", label: "Overall" },
  { value: "CATEGORY", label: "Category" },
  { value: "MONTHLY", label: "Monthly · UTC" },
  { value: "WEEKLY", label: "Weekly · UTC" },
];

export function LeaderboardPage() {
  const [scope, setScope] = useState<LeaderboardScope>("OVERALL");
  const [categoryId, setCategoryId] = useState("");
  const [categories, setCategories] = useState<Category[]>([]);
  const [board, setBoard] = useState<Leaderboard | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    studentApi
      .categories()
      .then(setCategories)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)));
  }, []);

  useEffect(() => {
    if (scope === "CATEGORY" && !categoryId) {
      return;
    }
    studentApi
      .leaderboard(scope, scope === "CATEGORY" ? categoryId : undefined)
      .then(setBoard)
      .catch((requestError: unknown) => {
        setError(getApiErrorMessage(requestError));
      });
  }, [scope, categoryId]);
  const currentBoard =
    board?.scope === scope &&
    (scope !== "CATEGORY" || board.category_id === categoryId)
      ? board
      : null;

  const selectScope = (next: LeaderboardScope) => {
    setError("");
    setScope(next);
  };

  return (
    <>
      <PageHeading
        eyebrow="Celebrate progress"
        title="Leaderboard"
        description="See how learners are doing across the platform and within your favorite subjects."
      />
      {error && <Alert>{error}</Alert>}
      <section className="panel p-4">
        <div className="flex flex-wrap gap-2">
          {scopes.map((item) => (
            <button
              className={`rounded-xl px-4 py-2.5 text-sm font-medium transition ${
                scope === item.value
                  ? "bg-cyan-300 text-slate-950"
                  : "bg-white/[0.04] text-slate-400 hover:bg-white/[0.08] hover:text-white"
              }`}
              key={item.value}
              onClick={() => selectScope(item.value)}
            >
              {item.label}
            </button>
          ))}
          {scope === "CATEGORY" && (
            <select
              aria-label="Select leaderboard category"
              className="input-control ml-auto max-w-xs"
              onChange={(event) => setCategoryId(event.target.value)}
              value={categoryId}
            >
              <option value="">Choose category</option>
              {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
            </select>
          )}
        </div>
      </section>

      {currentBoard && (
        <div className="mt-6">
          {currentBoard.window_start_utc && currentBoard.window_end_utc && (
            <p className="mb-4 text-xs text-slate-500">
              UTC window: {new Date(currentBoard.window_start_utc).toLocaleString(undefined, { timeZone: "UTC", timeZoneName: "short" })}
              {" → "}
              {new Date(currentBoard.window_end_utc).toLocaleString(undefined, { timeZone: "UTC", timeZoneName: "short" })}
            </p>
          )}
          {currentBoard.current_user_entry && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-cyan-300/20 bg-cyan-300/[0.06] p-4">
              <div className="flex items-center gap-3">
                <Trophy className="text-cyan-200" size={19} />
                <div>
                  <p className="text-xs text-cyan-100/70">Your current rank</p>
                  <p className="font-semibold text-white">#{currentBoard.current_user_entry.rank} · {currentBoard.current_user_entry.average_score}% average</p>
                </div>
              </div>
              <p className="text-xs text-slate-400">{currentBoard.current_user_entry.quizzes_completed} quizzes in this scope</p>
            </div>
          )}
          {currentBoard.entries.length ? (
            <section className="panel overflow-hidden">
              <div className="border-b border-white/[0.07] p-5">
                <div className="flex items-center gap-2">
                  <Crown className="text-amber-200" size={18} />
                  <h3 className="font-semibold text-white">Learner rankings</h3>
                </div>
                <p className="mt-1 text-xs text-slate-500">Ranked by best score per quiz, then completed quizzes and recency.</p>
              </div>
              <div className="overflow-x-auto">
                <table className="data-table min-w-[640px]">
                  <thead><tr><th>Rank</th><th>Student</th><th>Average best score</th><th>Quizzes</th><th>Latest best</th></tr></thead>
                  <tbody>
                    {currentBoard.entries.map((entry) => {
                      const current = entry.user_id === currentBoard.current_user_entry?.user_id;
                      return (
                        <tr className={current ? "bg-cyan-300/[0.035]" : ""} key={entry.user_id}>
                          <td>
                            <span className={`inline-flex h-8 w-8 items-center justify-center rounded-full ${
                              entry.rank === 1 ? "bg-amber-300/15 text-amber-200" : entry.rank === 2 ? "bg-slate-300/10 text-slate-200" : entry.rank === 3 ? "bg-orange-300/10 text-orange-200" : "bg-white/[0.04] text-slate-400"
                            }`}>
                              {entry.rank <= 3 ? <Medal size={15} /> : entry.rank}
                            </span>
                          </td>
                          <td className={current ? "font-semibold text-cyan-100" : "font-medium text-white"}>
                            {entry.user_name}{current && <span className="ml-2 text-[10px] uppercase tracking-wide text-cyan-300">You</span>}
                          </td>
                          <td className="font-semibold text-white">{Number(entry.average_score).toFixed(2)}%</td>
                          <td>{entry.quizzes_completed}</td>
                          <td className="text-xs">{new Date(entry.latest_best_finalized_at).toLocaleDateString()}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          ) : (
            <EmptyState title="No rankings for this scope yet" description="Complete a quiz to appear on the leaderboard." />
          )}
        </div>
      )}
      {scope === "CATEGORY" && !categoryId && (
        <div className="mt-6"><EmptyState title="Choose a category" description="Select a category to see its leaderboard." /></div>
      )}
    </>
  );
}
