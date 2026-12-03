import { Plus, Save, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Alert } from "./AuthShell";
import type {
  Difficulty,
  OptionUpdate,
  QuestionAdmin,
  QuestionInput,
  QuestionUpdate,
} from "../types/api";

interface QuestionDraft {
  question_text: string;
  marks: number;
  explanation: string;
  difficulty: Difficulty;
  options: OptionUpdate[];
}

function createDraft(question: QuestionAdmin | null): QuestionDraft {
  if (!question) {
    return {
      question_text: "",
      marks: 1,
      explanation: "",
      difficulty: "MEDIUM",
      options: [
        { option_text: "", is_correct: true },
        { option_text: "", is_correct: false },
      ],
    };
  }
  return {
    question_text: question.question_text,
    marks: question.marks,
    explanation: question.explanation ?? "",
    difficulty: question.difficulty,
    options: question.options.map(({ id, option_text, is_correct }) => ({
      id,
      option_text,
      is_correct,
    })),
  };
}

export function QuestionEditor({
  initial,
  locked,
  error,
  onSave,
  onDelete,
}: {
  initial: QuestionAdmin | null;
  locked: boolean;
  error: string;
  onSave: (payload: QuestionInput | QuestionUpdate) => Promise<void>;
  onDelete?: () => Promise<void>;
}) {
  const [draft, setDraft] = useState(() => createDraft(initial));
  const [busy, setBusy] = useState(false);

  const updateOption = (index: number, patch: Partial<OptionUpdate>) => {
    setDraft((current) => ({
      ...current,
      options: current.options.map((option, optionIndex) =>
        optionIndex === index ? { ...option, ...patch } : option,
      ),
    }));
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      const options = draft.options.map((option) => ({
        ...(initial && option.id ? { id: option.id } : {}),
        option_text: option.option_text.trim(),
        is_correct: option.is_correct,
      }));
      await onSave({
        question_text: draft.question_text.trim(),
        marks: Number(draft.marks),
        explanation: draft.explanation.trim() || null,
        difficulty: draft.difficulty,
        options,
      });
      if (!initial) setDraft(createDraft(null));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="space-y-4 rounded-2xl border border-white/[0.08] bg-slate-950/40 p-4" onSubmit={(event) => void submit(event)}>
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_120px_150px]">
        <label className="field-label">
          Question
          <textarea
            className="input-control min-h-20 resize-y"
            disabled={locked}
            maxLength={10000}
            onChange={(event) => setDraft((value) => ({ ...value, question_text: event.target.value }))}
            required
            value={draft.question_text}
          />
        </label>
        <label className="field-label">
          Marks
          <input
            className="input-control"
            disabled={locked}
            min={1}
            onChange={(event) => setDraft((value) => ({ ...value, marks: Number(event.target.value) }))}
            required
            type="number"
            value={draft.marks}
          />
        </label>
        <label className="field-label">
          Difficulty
          <select
            className="input-control"
            disabled={locked}
            onChange={(event) => setDraft((value) => ({ ...value, difficulty: event.target.value as Difficulty }))}
            value={draft.difficulty}
          >
            <option value="EASY">Easy</option>
            <option value="MEDIUM">Medium</option>
            <option value="HARD">Hard</option>
          </select>
        </label>
      </div>
      <label className="field-label">
        Explanation
        <textarea
          className="input-control min-h-16 resize-y"
          disabled={locked}
          maxLength={10000}
          onChange={(event) => setDraft((value) => ({ ...value, explanation: event.target.value }))}
          value={draft.explanation}
        />
      </label>
      <fieldset className="space-y-2" disabled={locked}>
        <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
          Answer options <span className="font-normal normal-case text-slate-500">· select one correct answer</span>
        </legend>
        {draft.options.map((option, index) => (
          <div className="flex items-center gap-2" key={option.id ?? index}>
            <input
              aria-label={`Mark option ${index + 1} as correct`}
              checked={option.is_correct}
              className="h-4 w-4 accent-cyan-400"
              name={`correct-${initial?.id ?? "new"}`}
              onChange={() =>
                setDraft((current) => ({
                  ...current,
                  options: current.options.map((item, itemIndex) => ({
                    ...item,
                    is_correct: itemIndex === index,
                  })),
                }))
              }
              type="radio"
            />
            <input
              className="input-control"
              maxLength={2000}
              onChange={(event) => updateOption(index, { option_text: event.target.value })}
              placeholder={`Option ${index + 1}`}
              required
              value={option.option_text}
            />
            {draft.options.length > 2 && (
              <button
                aria-label={`Remove option ${index + 1}`}
                className="icon-button text-slate-500 hover:text-rose-300"
                onClick={() =>
                  setDraft((current) => ({
                    ...current,
                    options: current.options
                      .filter((_, itemIndex) => itemIndex !== index)
                      .map((item, itemIndex) => ({
                        ...item,
                        is_correct: item.is_correct || itemIndex === 0,
                      })),
                  }))
                }
                type="button"
              >
                <Trash2 size={14} />
              </button>
            )}
          </div>
        ))}
        {!locked && (
          <button
            className="table-action"
            onClick={() =>
              setDraft((current) => ({
                ...current,
                options: [...current.options, { option_text: "", is_correct: false }],
              }))
            }
            type="button"
          >
            <Plus size={14} /> Add option
          </button>
        )}
      </fieldset>
      {!locked && (
        <div className="flex justify-end gap-2">
          {onDelete && (
            <button className="button-secondary text-rose-200" onClick={() => void onDelete()} type="button">
              <Trash2 size={15} /> Delete
            </button>
          )}
          <button className="button-primary" disabled={busy} type="submit">
            <Save size={15} /> {busy ? "Saving…" : initial ? "Save question" : "Add question"}
          </button>
        </div>
      )}
    </form>
  );
}
