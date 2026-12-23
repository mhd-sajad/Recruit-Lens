import React, { useState } from "react";
import { AlertTriangle, ArrowLeft } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import type { JobItem } from "../../lib/mockData";
import { ResumePicker, describeSkipped } from "../common/ResumePicker";

interface AddCandidatesScreenProps {
  job: JobItem;
  onNavigate: (path: string) => void;
  onUploadSuccess?: (count: number) => void;
}

export const AddCandidatesScreen: React.FC<AddCandidatesScreenProps> = ({
  job,
  onNavigate,
  onUploadSuccess,
}) => {
  const [files, setFiles] = useState<File[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const handleUpload = async () => {
    setIsUploading(true);
    setProblem(null);
    try {
      const { resume_count, skipped } = await api.uploadResumes(job.id, files);
      onUploadSuccess?.(resume_count);
      if (skipped.length === 0) {
        onNavigate(`/jobs/${job.id}/candidates`);
      } else {
        setFiles([]);
        setProblem(`${resume_count} added. ${describeSkipped(skipped)}`);
      }
    } catch (err: unknown) {
      setProblem(err instanceof ApiError ? err.message : "Could not reach the server.");
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto py-8 px-4 sm:px-6 space-y-6">
      <div>
        <button
          onClick={() => onNavigate(`/jobs/${job.id}/candidates`)}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-400 hover:text-indigo-300 mb-2 cursor-pointer"
        >
          <ArrowLeft size={14} />
          Back to ranked candidates
        </button>
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Add candidates</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1">{job.title}</p>
      </div>

      {problem && (
        <div
          role="alert"
          className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-sm flex gap-2"
        >
          <AlertTriangle size={16} className="shrink-0 mt-0.5" />
          <span>{problem}</span>
        </div>
      )}

      <ResumePicker files={files} onChange={setFiles} />

      <button
        onClick={handleUpload}
        disabled={isUploading || files.length === 0}
        className="px-4 py-2 rounded-lg text-sm font-semibold bg-indigo-600 hover:bg-indigo-500 text-white cursor-pointer disabled:opacity-50"
      >
        {isUploading ? "Uploading…" : `Upload ${files.length || ""} resume${files.length === 1 ? "" : "s"}`}
      </button>
    </div>
  );
};
