import React, { useRef, useState } from "react";
import { FileText, Trash2, Upload } from "lucide-react";
import type { SkippedFile } from "../../lib/api";

/** Drop zone and list of chosen resumes, shared by Create job and Add candidates. */
export const ResumePicker: React.FC<{ files: File[]; onChange: (files: File[]) => void }> = ({
  files,
  onChange,
}) => {
  const input = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const add = (list: FileList | null) => {
    if (list) onChange([...files, ...Array.from(list)]);
  };

  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          add(e.dataTransfer.files);
        }}
        className={`w-full border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
          isDragging
            ? "border-indigo-500 bg-indigo-500/10"
            : "border-[var(--border-default)] hover:border-indigo-500/50 hover:bg-[var(--bg-subtle)]"
        }`}
      >
        <Upload size={32} className="mx-auto text-indigo-400 mb-3" />
        <span className="block text-sm font-semibold text-[var(--text-primary)]">
          Drop resumes here or click to browse
        </span>
        <span className="block text-xs text-[var(--text-secondary)] mt-1">
          PDF or Word (.docx), up to 10 MB each
        </span>
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept=".pdf,.docx"
        aria-label="Resume files"
        className="hidden"
        onChange={(e) => {
          add(e.target.files);
          e.target.value = "";
        }}
      />
      {files.length > 0 && (
        <ul className="space-y-1.5 max-h-60 overflow-y-auto">
          {files.map((f, i) => (
            <li
              key={`${f.name}-${i}`}
              className="flex items-center gap-2 p-2.5 rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-default)] text-xs"
            >
              <FileText size={16} className="text-indigo-400 shrink-0" />
              <span className="flex-1 truncate text-[var(--text-primary)]">{f.name}</span>
              <button
                type="button"
                onClick={() => onChange(files.filter((_, n) => n !== i))}
                className="p-1 text-[var(--text-secondary)] hover:text-rose-400"
                aria-label={`Remove ${f.name}`}
              >
                <Trash2 size={13} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};

export const describeSkipped = (skipped: SkippedFile[]): string =>
  `Not added. ${skipped.map((s) => `${s.filename}: ${s.reason}.`).join(" ")}`;
