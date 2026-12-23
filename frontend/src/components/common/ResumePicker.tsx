import React, { useRef, useState } from "react";
import { FileText, Trash2, Upload } from "lucide-react";
import type { SkippedFile } from "../../types/api";

/** Drop zone and list of chosen resumes, shared by Create job and Add candidates. */
export const ResumePicker: React.FC<{ files: File[]; onChange: (files: File[]) => void }> = ({ files, onChange }) => {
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
        className={`w-full rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
          isDragging ? "border-accent bg-accent-soft" : "border-field hover:border-accent hover:bg-subtle"
        }`}
      >
        <Upload size={28} className="mx-auto mb-3 text-accent" aria-hidden />
        <span className="block font-semibold">Drop resumes here or click to browse</span>
        <span className="mt-1 block text-sm text-muted">PDF or Word (.docx), up to 10 MB each</span>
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
        <ul className="max-h-60 space-y-1.5 overflow-y-auto">
          {files.map((f, i) => (
            <li key={`${f.name}-${i}`} className="flex items-center gap-2 rounded-lg bg-subtle px-3 py-2 text-sm">
              <FileText size={16} className="shrink-0 text-accent" aria-hidden />
              <span className="flex-1 truncate">{f.name}</span>
              <button
                type="button"
                onClick={() => onChange(files.filter((_, n) => n !== i))}
                className="p-1 text-muted hover:text-bad"
                aria-label={`Remove ${f.name}`}
              >
                <Trash2 size={15} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};

export const SkippedFiles: React.FC<{ skipped: SkippedFile[] }> = ({ skipped }) => (
  <ul>
    {skipped.map((s) => (
      <li key={s.filename}>
        {s.filename}: {s.reason}.
      </li>
    ))}
  </ul>
);
