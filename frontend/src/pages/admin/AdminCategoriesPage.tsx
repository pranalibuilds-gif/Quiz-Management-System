import { Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { adminApi, getApiErrorMessage } from "../../api/http";
import { Alert } from "../../components/AuthShell";
import { EmptyState, PageHeading } from "../../components/Primitives";
import type { Category } from "../../types/api";

export function AdminCategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [editing, setEditing] = useState<Category | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const loadCategories = async () => {
    try {
      setCategories(await adminApi.categories());
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(() => void loadCategories(), 0);
    return () => window.clearTimeout(timer);
  }, []);

  const resetForm = () => {
    setEditing(null);
    setName("");
    setDescription("");
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setBusy(true);
    const payload = { name: name.trim(), description: description.trim() || null };
    try {
      if (editing) await adminApi.updateCategory(editing.id, payload);
      else await adminApi.createCategory(payload);
      resetForm();
      setLoading(true);
      await loadCategories();
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  const beginEdit = (category: Category) => {
    setEditing(category);
    setName(category.name);
    setDescription(category.description ?? "");
    setError("");
  };

  const remove = async (category: Category) => {
    if (!window.confirm(`Delete "${category.name}"?`)) return;
    setError("");
    try {
      await adminApi.deleteCategory(category.id);
      setLoading(true);
      await loadCategories();
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  };

  return (
    <>
      <PageHeading
        eyebrow="Content taxonomy"
        title="Categories"
        description="Keep the quiz library organized. Categories with attached quizzes cannot be deleted."
      />
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section className="panel overflow-hidden">
          {loading ? (
            <p className="p-8 text-sm text-slate-400">Loading categories…</p>
          ) : categories.length ? (
            <div className="overflow-x-auto">
              <table className="data-table min-w-[500px]">
                <thead><tr><th>Category</th><th>Quizzes</th><th className="text-right">Actions</th></tr></thead>
                <tbody>
                  {categories.map((category) => (
                    <tr key={category.id}>
                      <td>
                        <p className="font-medium text-white">{category.name}</p>
                        <p className="mt-1 max-w-md truncate text-xs text-slate-500">{category.description || "No description"}</p>
                      </td>
                      <td>{category.quiz_count}</td>
                      <td>
                        <div className="flex justify-end gap-2">
                          <button aria-label={`Edit ${category.name}`} className="icon-button" onClick={() => beginEdit(category)}>
                            <Pencil size={15} />
                          </button>
                          <button aria-label={`Delete ${category.name}`} className="icon-button text-rose-300" onClick={() => void remove(category)}>
                            <Trash2 size={15} />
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
              <EmptyState title="No categories yet" description="Add a category to start organizing quizzes." />
            </div>
          )}
        </section>

        <section className="panel h-fit p-5">
          <div className="mb-5 flex items-center gap-3">
            <div className="rounded-xl bg-cyan-300/10 p-2 text-cyan-200"><Plus size={18} /></div>
            <div>
              <h3 className="font-semibold text-white">{editing ? "Edit category" : "New category"}</h3>
              <p className="text-xs text-slate-500">Names are unique across the library.</p>
            </div>
          </div>
          <form className="space-y-4" onSubmit={(event) => void submit(event)}>
            <label className="field-label">
              Name
              <input className="input-control" maxLength={120} onChange={(event) => setName(event.target.value)} required value={name} />
            </label>
            <label className="field-label">
              Description
              <textarea className="input-control min-h-28 resize-y" maxLength={2000} onChange={(event) => setDescription(event.target.value)} value={description} />
            </label>
            <div className="flex gap-2">
              <button className="button-primary flex-1" disabled={busy || !name.trim()} type="submit">
                {busy ? "Saving…" : editing ? "Save changes" : "Create category"}
              </button>
              {editing && <button className="button-secondary" onClick={resetForm} type="button">Cancel</button>}
            </div>
          </form>
        </section>
      </div>
    </>
  );
}
