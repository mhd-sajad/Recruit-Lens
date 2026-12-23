import React, { useState } from "react";
import { Plus, X } from "lucide-react";
import { EDUCATION } from "../lib/labels";
import type { Requirements } from "../lib/requirements";
import { Button } from "./common/Button";

const AddSkill: React.FC<{ label: string; onAdd: (name: string) => void }> = ({ label, onAdd }) => {
  const [name, setName] = useState("");
  const add = () => {
    if (name.trim()) onAdd(name.trim());
    setName("");
  };
  return (
    <div className="mt-3 flex gap-2">
      <input
        aria-label={label}
        placeholder={label}
        className="field"
        maxLength={200}
        value={name}
        onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            add();
          }
        }}
      />
      <Button variant="secondary" icon={<Plus size={16} aria-hidden />} onClick={add} disabled={!name.trim()}>
        Add
      </Button>
    </div>
  );
};

export const RequirementsEditor: React.FC<{ value: Requirements; onChange: (value: Requirements) => void }> = ({
  value,
  onChange,
}) => {
  const total = value.must.reduce((sum, m) => sum + m.importance, 0);
  const has = (name: string) =>
    [...value.must.map((m) => m.name), ...value.nice].some((n) => n.toLowerCase() === name.toLowerCase());

  return (
    <div className="space-y-6">
      <fieldset>
        <legend className="font-semibold">Must have</legend>
        <p className="text-sm text-muted">
          Write a choice as “AWS or Azure”. Move the slider to make one count more than the others.
        </p>
        <ul className="mt-3 divide-y rounded-lg border">
          {value.must.map((m, i) => (
            <li key={m.name} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-sm">
              <span className="min-w-32 flex-1 font-medium">{m.name}</span>
              <input
                type="range"
                min={0.5}
                max={10}
                step="any"
                aria-label={`Importance of ${m.name}`}
                className="w-28 accent-blue-600"
                value={m.importance}
                onChange={(e) =>
                  onChange({
                    ...value,
                    must: value.must.map((x, n) => (n === i ? { ...x, importance: Number(e.target.value) } : x)),
                  })
                }
              />
              <span className="w-10 text-right text-muted tabular-nums">
                {total ? Math.round((100 * m.importance) / total) : 0}%
              </span>
              <button
                type="button"
                aria-label={`Remove ${m.name}`}
                className="p-1 text-muted hover:text-bad"
                onClick={() => onChange({ ...value, must: value.must.filter((_, n) => n !== i) })}
              >
                <X size={16} />
              </button>
            </li>
          ))}
          {value.must.length === 0 && <li className="p-3 text-sm text-muted">Nothing yet. Add what the job needs.</li>}
        </ul>
        <AddSkill
          label="Add a must have"
          onAdd={(name) => !has(name) && onChange({ ...value, must: [...value.must, { name, importance: 5 }] })}
        />
      </fieldset>

      <fieldset>
        <legend className="font-semibold">Nice to have</legend>
        <ul className="mt-2 flex flex-wrap gap-2">
          {value.nice.map((name) => (
            <li key={name} className="inline-flex items-center gap-1 rounded-full bg-subtle py-1 pr-1.5 pl-3 text-sm">
              {name}
              <button
                type="button"
                aria-label={`Remove ${name}`}
                className="rounded-full p-0.5 text-muted hover:text-bad"
                onClick={() => onChange({ ...value, nice: value.nice.filter((n) => n !== name) })}
              >
                <X size={14} />
              </button>
            </li>
          ))}
        </ul>
        <AddSkill
          label="Add a nice to have"
          onAdd={(name) => !has(name) && onChange({ ...value, nice: [...value.nice, name] })}
        />
      </fieldset>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="label">
          Minimum years of experience
          <input
            type="number"
            min={0}
            max={50}
            step={0.5}
            className="field mt-1 font-normal"
            value={value.years}
            onChange={(e) => onChange({ ...value, years: Math.min(50, Math.max(0, Number(e.target.value))) })}
          />
        </label>
        <label className="label">
          Minimum education
          <select
            className="field mt-1 font-normal"
            value={value.education}
            onChange={(e) => onChange({ ...value, education: Number(e.target.value) })}
          >
            {EDUCATION.map((name, rank) => (
              <option key={name} value={rank}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </div>
    </div>
  );
};
