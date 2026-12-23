import React, { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  AlertTriangle,
  Plus,
  Trash2,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { useAuth } from "../../context/AuthContext";
import { ResumePicker, describeSkipped } from "../common/ResumePicker";
import { jobResponseToJobItem } from "../../lib/transformers";
import type { JobItem } from "../../lib/mockData";

interface CreateRequisitionScreenProps {
  initialStep?: number;
  onNavigate: (path: string) => void;
  onJobCreated: (job: JobItem) => void;
}

export const CreateRequisitionScreen: React.FC<CreateRequisitionScreenProps> = ({
  initialStep = 1,
  onNavigate,
  onJobCreated,
}) => {
  const { refreshJobs } = useAuth();
  const [step, setStep] = useState<1 | 2 | 3>(
    initialStep === 2 ? 2 : initialStep === 3 ? 3 : 1
  );

  // Step 1: Role Details (starts clean - no hardcoded demo values)
  const [title, setTitle] = useState("");
  const [department, setDepartment] = useState("");
  const [minExpYears, setMinExpYears] = useState(0);
  const [minEducation, setMinEducation] = useState(0);
  const [jdText, setJdText] = useState("");
  const [isExtracting, setIsExtracting] = useState(false);

  // Step 2: Skills & Weights (starts empty)
  const [mustHaves, setMustHaves] = useState<Array<{ name: string; weight: number }>>([]);
  const [niceToHaves, setNiceToHaves] = useState<string[]>([]);

  const [newSkillName, setNewSkillName] = useState("");
  const [newNiceToHave, setNewNiceToHave] = useState("");

  // Step 3: Files (Clean initial state - zero hardcoded mock files)
  const [files, setFiles] = useState<File[]>([]);
  const [createdJobId, setCreatedJobId] = useState<string | null>(null);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const totalWeight = mustHaves.reduce((acc, cur) => acc + cur.weight, 0);
  const isWeightValid = mustHaves.length > 0 && totalWeight === 100;

  const handleWeightChange = (index: number, val: number) => {
    const updated = [...mustHaves];
    updated[index]!.weight = Math.max(0, Math.min(100, val));
    setMustHaves(updated);
  };

  const handleAutoBalance = () => {
    if (mustHaves.length === 0) return;
    const count = mustHaves.length;
    const base = Math.floor(100 / count);
    let remainder = 100 - base * count;
    const balanced = mustHaves.map((m) => {
      const extra = remainder > 0 ? 1 : 0;
      if (remainder > 0) remainder--;
      return { ...m, weight: base + extra };
    });
    setMustHaves(balanced);
  };

  const handleAddSkill = () => {
    if (!newSkillName.trim()) return;
    const existingCount = mustHaves.length;
    const defaultW = existingCount === 0 ? 100 : 10;
    setMustHaves([...mustHaves, { name: newSkillName.trim(), weight: defaultW }]);
    setNewSkillName("");
  };

  const handleRemoveSkill = (index: number) => {
    setMustHaves(mustHaves.filter((_, i) => i !== index));
  };

  const handleAddNiceToHave = () => {
    if (!newNiceToHave.trim()) return;
    setNiceToHaves([...niceToHaves, newNiceToHave.trim()]);
    setNewNiceToHave("");
  };

  const handleRemoveNiceToHave = (index: number) => {
    setNiceToHaves(niceToHaves.filter((_, i) => i !== index));
  };

  const handleProceedToStep2 = async () => {
    if (!title.trim() || !jdText.trim()) return;
    setIsExtracting(true);
    setSubmitError(null);

    try {
      const extracted = await api.extractRequirements(jdText);
      setMustHaves(
        extracted.must_have_skills.map((name) => ({
          name,
          weight: extracted.suggested_weights[name] ?? 0,
        }))
      );
      setNiceToHaves(extracted.nice_to_have_skills);
      setMinExpYears(extracted.min_years_experience ?? 0);
      setMinEducation(extracted.min_education_rank);
      setStep(2);
    } catch (err: unknown) {
      setSubmitError(err instanceof ApiError ? err.message : "Could not reach the server.");
    } finally {
      setIsExtracting(false);
    }
  };

  const handleFinish = async () => {
    if (!isWeightValid) {
      setStep(2);
      setSubmitError("Weights must sum to exactly 100% before finishing.");
      return;
    }

    setIsSubmitting(true);
    setSubmitError(null);

    // Normalize weights to float values summing to 1.0
    const weightMap = Object.fromEntries(
      mustHaves.map((m) => [m.name, m.weight / 100])
    );

    try {
      let jobId = createdJobId;
      if (!jobId) {
        const createdJob = await api.createJob({
          title: title.trim(),
          department: department.trim() || undefined,
          raw_text: jdText,
          weights: weightMap,
          requirements: {
            must_have_skills: mustHaves.map((m) => m.name),
            nice_to_have_skills: niceToHaves,
            min_years_experience: minExpYears,
            min_education_rank: minEducation,
          },
        });
        jobId = createdJob.id;
        setCreatedJobId(jobId);
        onJobCreated(jobResponseToJobItem(createdJob));
      }
      if (files.length > 0) {
        const { skipped } = await api.uploadResumes(jobId, files);
        if (skipped.length > 0) {
          setFiles([]);
          setSubmitError(`The job is saved. ${describeSkipped(skipped)}`);
          return;
        }
      }
      await refreshJobs();
      onNavigate(`/jobs/${jobId}/candidates`);
    } catch (err: unknown) {
      setSubmitError(err instanceof ApiError ? err.message : "Could not reach the server.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto py-8 px-4 sm:px-6">
      {/* Step Progress Header */}
      <div className="mb-8">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs font-semibold text-indigo-400 uppercase tracking-wider">
              NEW REQUISITION · STEP {step} OF 3
            </span>
          </div>
          <button
            onClick={() => onNavigate("/requisitions")}
            className="text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            Cancel
          </button>
        </div>

        {/* Step Tabs Indicator */}
        <div className="grid grid-cols-3 gap-2">
          {[
            { s: 1, label: "Role Details" },
            { s: 2, label: "Skills & Scoring" },
            { s: 3, label: "Candidate CVs" },
          ].map((st) => (
            <div
              key={st.s}
              className={`h-2 rounded-full transition-colors ${
                st.s <= step ? "bg-indigo-600" : "bg-[var(--border-default)]"
              }`}
            />
          ))}
        </div>
      </div>

      {submitError && (
        <div className="mb-6 p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center gap-2">
          <AlertTriangle size={16} className="shrink-0" />
          <span>{submitError}</span>
        </div>
      )}

      {/* STEP 1: DESCRIBE THE ROLE */}
      {step === 1 && (
        <div className="p-6 rounded-xl border border-[var(--border-default)] bg-[var(--bg-surface)] space-y-6">
          <div>
            <h1 className="text-xl font-bold text-[var(--text-primary)]">
              Describe the role
            </h1>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              Enter the role details and paste the job description. Recruit Lens will extract the key skills in Step 2.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                Job Title
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-lg border border-[var(--border-default)] bg-[var(--bg-canvas)] text-[var(--text-primary)] focus:outline-none focus:border-indigo-500"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[var(--text-primary)] mb-1">
                Department
              </label>
              <input
                type="text"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-lg border border-[var(--border-default)] bg-[var(--bg-canvas)] text-[var(--text-primary)] focus:outline-none focus:border-indigo-500"
                required
              />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-semibold text-[var(--text-primary)]">
                Job Description
              </label>
            </div>
            <textarea
              rows={8}
              value={jdText}
              onChange={(e) => setJdText(e.target.value)}
              className="w-full p-3 text-xs font-mono rounded-lg border border-[var(--border-default)] bg-[var(--bg-canvas)] text-[var(--text-primary)] focus:outline-none focus:border-indigo-500 leading-relaxed"
            />
          </div>

          <div className="pt-4 border-t border-[var(--border-default)] flex justify-end">
            <button
              type="button"
              onClick={handleProceedToStep2}
              disabled={!title.trim() || !jdText.trim() || isExtracting}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-xs transition-colors disabled:opacity-50 cursor-pointer"
            >
              {isExtracting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Extracting Requirements…
                </>
              ) : (
                <>
                  Next: Skills & Scoring
                  <ArrowRight size={14} />
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: CONFIRM SKILLS AND SCORING */}
      {step === 2 && (
        <div className="p-6 rounded-xl border border-[var(--border-default)] bg-[var(--bg-surface)] space-y-6">
          <div className="flex items-start justify-between">
            <div>
              <h1 className="text-xl font-bold text-[var(--text-primary)]">
                Confirm skills and scoring
              </h1>
              <p className="text-xs text-[var(--text-secondary)] mt-1">
                Correct anything we misread. What you confirm here is what candidates are scored against. Write a choice as &quot;AWS or Azure&quot;. Weights must sum to exactly 100%.
              </p>
            </div>
            <button
              type="button"
              onClick={handleAutoBalance}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border border-[var(--border-default)] bg-[var(--bg-subtle)] text-[var(--text-primary)] hover:bg-[var(--border-default)] transition-colors cursor-pointer"
              title="Equally distribute weights across all must-have skills to sum to 100%"
            >
              <RefreshCw size={12} />
              Auto-balance weights
            </button>
          </div>

          {/* Weight Sum Indicator */}
          <div
            className={`p-3 rounded-lg border flex items-center justify-between text-xs font-mono font-semibold ${
              isWeightValid
                ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-400"
                : "bg-amber-500/10 border-amber-500/20 text-amber-400"
            }`}
          >
            <span>Total Weight: {totalWeight}% / 100%</span>
            <span>{isWeightValid ? "✓ Weights valid" : `${100 - totalWeight}% remaining`}</span>
          </div>

          {/* Must Haves Skills List */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <label className="block text-xs font-semibold text-[var(--text-primary)]">
                Must-Have Skills & Weights
              </label>
              <span className="text-[11px] font-mono text-[var(--text-secondary)]">
                {mustHaves.length} requirement{mustHaves.length === 1 ? "" : "s"}
              </span>
            </div>

            {mustHaves.length === 0 ? (
              <div className="p-6 text-center rounded-lg bg-[var(--bg-subtle)] border border-dashed border-[var(--border-default)] text-xs text-[var(--text-secondary)]">
                No must-have skills extracted yet. Type a skill name below and click &quot;Add&quot; to define your role requirements.
              </div>
            ) : (
              mustHaves.map((sk, idx) => (
                <div
                  key={idx}
                  className="flex items-center gap-3 p-3 rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-default)]"
                >
                  <span className="text-xs font-semibold text-[var(--text-primary)] flex-1">
                    {sk.name}
                  </span>

                  <div className="flex items-center gap-2">
                    <input
                      type="range"
                      min="0"
                      max="100"
                      value={sk.weight}
                      onChange={(e) => handleWeightChange(idx, parseInt(e.target.value) || 0)}
                      className="w-28 accent-indigo-600"
                    />
                    <span className="font-mono text-xs font-bold text-indigo-400 w-12 text-right">
                      {sk.weight}%
                    </span>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleRemoveSkill(idx)}
                    className="p-1 text-[var(--text-secondary)] hover:text-rose-400 transition-colors"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))
            )}

            {/* Add Skill */}
            <div className="flex gap-2 pt-2">
              <input
                type="text"
                placeholder="Add another required skill..."
                value={newSkillName}
                onChange={(e) => setNewSkillName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddSkill();
                  }
                }}
                className="flex-1 px-3 py-1.5 text-xs rounded-lg border border-[var(--border-default)] bg-[var(--bg-canvas)] text-[var(--text-primary)] focus:outline-none focus:border-indigo-500"
              />
              <button
                type="button"
                onClick={handleAddSkill}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-default)] text-[var(--text-primary)] hover:bg-[var(--border-default)] transition-colors flex items-center gap-1 cursor-pointer"
              >
                <Plus size={14} />
                Add
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-4 border-t border-[var(--border-default)]">
            <label className="block text-xs font-semibold text-[var(--text-primary)]">
              Minimum years of experience
              <input
                type="number"
                min="0"
                max="50"
                value={minExpYears}
                onChange={(e) => setMinExpYears(Math.min(50, Math.max(0, Number(e.target.value))))}
                className="mt-1 w-full px-3 py-2 text-xs rounded-lg border border-[var(--border-default)] bg-[var(--bg-canvas)] text-[var(--text-primary)]"
              />
            </label>
            <label className="block text-xs font-semibold text-[var(--text-primary)]">
              Minimum education
              <select
                value={minEducation}
                onChange={(e) => setMinEducation(Number(e.target.value))}
                className="mt-1 w-full px-3 py-2 text-xs rounded-lg border border-[var(--border-default)] bg-[var(--bg-canvas)] text-[var(--text-primary)]"
              >
                {["None", "Associate", "Bachelor's", "Master's", "Doctorate"].map((name, rank) => (
                  <option key={name} value={rank}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {/* Nice to Haves */}
          <div className="space-y-3 pt-4 border-t border-[var(--border-default)]">
            <label className="block text-xs font-semibold text-[var(--text-primary)]">
              Nice-to-Have Skills (Tie-breakers)
            </label>
            <div className="flex flex-wrap gap-2">
              {niceToHaves.map((nth, i) => (
                <span
                  key={i}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-indigo-500/10 text-indigo-300 border border-indigo-500/20"
                >
                  <span>{nth}</span>
                  <button
                    type="button"
                    onClick={() => handleRemoveNiceToHave(i)}
                    className="text-indigo-400 hover:text-rose-400"
                    title="Remove"
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>

            {/* Add Nice to Have */}
            <div className="flex gap-2 pt-1">
              <input
                type="text"
                placeholder="Add nice-to-have skill..."
                value={newNiceToHave}
                onChange={(e) => setNewNiceToHave(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddNiceToHave();
                  }
                }}
                className="flex-1 px-3 py-1.5 text-xs rounded-lg border border-[var(--border-default)] bg-[var(--bg-canvas)] text-[var(--text-primary)] focus:outline-none focus:border-indigo-500"
              />
              <button
                type="button"
                onClick={handleAddNiceToHave}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-default)] text-[var(--text-primary)] hover:bg-[var(--border-default)] transition-colors flex items-center gap-1 cursor-pointer"
              >
                <Plus size={14} />
                Add
              </button>
            </div>
          </div>

          <div className="pt-4 border-t border-[var(--border-default)] flex items-center justify-between">
            <button
              onClick={() => setStep(1)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold border border-[var(--border-default)] text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer"
            >
              <ArrowLeft size={14} />
              Back
            </button>

            <button
              onClick={() => setStep(3)}
              disabled={!isWeightValid}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-xs transition-colors disabled:opacity-50 cursor-pointer"
            >
              Next: Add Candidates
              <ArrowRight size={14} />
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: CANDIDATE CVS */}
      {step === 3 && (
        <div className="p-6 rounded-xl border border-[var(--border-default)] bg-[var(--bg-surface)] space-y-6">
          <div>
            <h1 className="text-xl font-bold text-[var(--text-primary)]">
              Add candidate CVs
            </h1>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              Add resumes as PDF or Word files, up to 10 MB each. Exact copies are skipped.
            </p>
          </div>

          <ResumePicker files={files} onChange={setFiles} />

          <div className="pt-4 border-t border-[var(--border-default)] flex items-center justify-between">
            <button
              onClick={() => setStep(2)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold border border-[var(--border-default)] text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer"
            >
              <ArrowLeft size={14} />
              Back
            </button>

            <button
              onClick={handleFinish}
              disabled={isSubmitting}
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-xs transition-colors cursor-pointer"
            >
              {isSubmitting ? (
                <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              ) : (
                <>
                  Finish & View Candidates
                  <ArrowRight size={14} />
                </>
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
