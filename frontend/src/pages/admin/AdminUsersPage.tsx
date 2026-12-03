import { Search, UserRound, UserRoundX } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { adminApi, getApiErrorMessage } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, Modal, PageHeading, StatusPill } from "../../components/Primitives";
import { formatDateTime } from "../../utils/datetime";
import type { AdminUserDetail, AdminUserListItem, UserStatus } from "../../types/api";

const PAGE_SIZE = 10;

export function AdminUsersPage() {
  const [users, setUsers] = useState<AdminUserListItem[]>([]);
  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<"" | UserStatus>("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await adminApi.users({
        search: search.trim() || undefined,
        status: status || undefined,
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      });
      setUsers(response.items);
      setTotal(response.total);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, [page, search, status]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadUsers(), 250);
    return () => window.clearTimeout(timer);
  }, [loadUsers]);

  const changeStatus = async (user: AdminUserListItem) => {
    const nextStatus: UserStatus = user.status === "ACTIVE" ? "INACTIVE" : "ACTIVE";
    try {
      await adminApi.setUserStatus(user.id, nextStatus);
      setUsers((current) =>
        current.map((item) => (item.id === user.id ? { ...item, status: nextStatus } : item)),
      );
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  };

  const deleteUser = async (user: AdminUserListItem) => {
    if (!window.confirm(`Delete ${user.name}? This cannot be undone.`)) return;
    try {
      await adminApi.deleteUser(user.id);
      await loadUsers();
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  };

  const showDetail = async (user: AdminUserListItem) => {
    try {
      setDetail(await adminApi.user(user.id));
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  };

  return (
    <>
      <PageHeading
        eyebrow="Learner directory"
        title="Student accounts"
        description="Search the roster, manage account access, and review each student's assessment history."
      />
      {error && <Alert>{error}</Alert>}
      <section className="panel overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-white/[0.07] p-4 sm:flex-row">
          <label className="relative min-w-0 flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
            <input
              className="input-control pl-10"
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              placeholder="Search name or email"
              value={search}
            />
          </label>
          <select
            aria-label="Filter by account status"
            className="input-control sm:w-44"
            onChange={(event) => {
              setStatus(event.target.value as "" | UserStatus);
              setPage(1);
            }}
            value={status}
          >
            <option value="">All account statuses</option>
            <option value="ACTIVE">Active</option>
            <option value="INACTIVE">Inactive</option>
          </select>
        </div>
        {loading ? (
          <p className="p-8 text-sm text-slate-400">Loading students…</p>
        ) : users.length ? (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[820px]">
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Account</th>
                  <th>Quizzes</th>
                  <th>Average</th>
                  <th>Highest</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <tr key={user.id}>
                    <td>
                      <div className="font-medium text-white">{user.name}</div>
                      <div className="mt-1 text-xs text-slate-500">{user.email}</div>
                    </td>
                    <td><StatusPill status={user.status} /></td>
                    <td>{user.quizzes_attempted}</td>
                    <td>{user.average_score === null ? "—" : `${Number(user.average_score).toFixed(1)}%`}</td>
                    <td>{user.highest_score === null ? "—" : `${Number(user.highest_score).toFixed(1)}%`}</td>
                    <td>
                      <div className="flex justify-end gap-2">
                        <button className="table-action" onClick={() => void showDetail(user)}>
                          History
                        </button>
                        <button className="table-action" onClick={() => void changeStatus(user)}>
                          {user.status === "ACTIVE" ? "Deactivate" : "Activate"}
                        </button>
                        <button
                          aria-label={`Delete ${user.name}`}
                          className="icon-button text-rose-300"
                          onClick={() => void deleteUser(user)}
                        >
                          <UserRoundX size={15} />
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
            <EmptyState title="No students found" description="Try a different search or status filter." />
          </div>
        )}
        <div className="flex items-center justify-between border-t border-white/[0.07] px-4 py-3 text-xs text-slate-500">
          <span>
            {total ? `${(page - 1) * PAGE_SIZE + 1}–${Math.min(page * PAGE_SIZE, total)} of ${total}` : "0 students"}
          </span>
          <div className="flex gap-2">
            <button className="table-action" disabled={page === 1} onClick={() => setPage((value) => value - 1)}>
              Previous
            </button>
            <button
              className="table-action"
              disabled={page * PAGE_SIZE >= total}
              onClick={() => setPage((value) => value + 1)}
            >
              Next
            </button>
          </div>
        </div>
      </section>

      {detail && (
        <Modal title="Student assessment history" onClose={() => setDetail(null)}>
          <div className="mb-5 flex items-center gap-3">
            <div className="grid h-11 w-11 place-items-center rounded-full bg-cyan-300/10 text-cyan-200">
              <UserRound size={20} />
            </div>
            <div>
              <p className="font-medium text-white">{detail.name}</p>
              <p className="text-sm text-slate-400">{detail.email}</p>
            </div>
          </div>
          <div className="mb-4 grid grid-cols-3 gap-3">
            <MiniStat label="Quizzes" value={detail.quizzes_attempted} />
            <MiniStat label="Average score" value={detail.average_score === null ? "—" : `${Number(detail.average_score).toFixed(1)}%`} />
            <MiniStat label="Highest score" value={detail.highest_score === null ? "—" : `${Number(detail.highest_score).toFixed(1)}%`} />
          </div>
          <div className="max-h-[50vh] overflow-auto">
            {detail.attempts.length ? (
              <table className="data-table">
                <thead><tr><th>Quiz</th><th>Status</th><th>Score</th><th>Finalized</th></tr></thead>
                <tbody>
                  {detail.attempts.map((attempt) => (
                    <tr key={attempt.attempt_id}>
                      <td className="font-medium text-slate-200">{attempt.quiz_title}</td>
                      <td><StatusPill status={attempt.status} /></td>
                      <td>{attempt.percentage === null ? "—" : `${Number(attempt.percentage).toFixed(1)}%`}</td>
                      <td className="text-xs">{formatDateTime(attempt.finalized_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <EmptyState title="No attempts yet" description="This student's finalized attempts will appear here." />
            )}
          </div>
        </Modal>
      )}
    </>
  );
}

function MiniStat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-xl bg-white/[0.04] p-3">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className="mt-1 font-semibold text-white">{value}</p>
    </div>
  );
}
