import React, { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useToast } from "../common/Toast";
import { api, errorText } from "../../lib/api";
import { useAction, useJob } from "../../lib/queries";
import { fromForm, NO_REQUIREMENTS, toForm, type Requirements } from "../../lib/requirements";
import { navigate, type Route } from "../../lib/router";
import type { JobResponse, SkippedFile } from "../../types/api";
import { Button, ButtonLink } from "../common/Button";
import { Confirm } from "../common/Confirm";
import { Page, Section } from "../common/Page";
import { ResumePicker, SkippedFiles } from "../common/ResumePicker";
import { Loaded, Notice } from "../common/StateViews";
import { RequirementsEditor } from "../RequirementsEditor";

interface Details {
  title: string;
  department: string;
  raw_text: string;
}

const DetailFields: React.FC<{ value: Details; onChange: (value: Details) => void }> = ({ value, onChange }) => (
  <div className="space-y-4">
    <div className="grid gap-4 sm:grid-cols-2">
      <label className="label">
        Job title
        <input
          required
          minLength={2}
          maxLength={255}
          className="field mt-1 font-normal"
          value={value.title}
          onChange={(e) => onChange({ ...value, title: e.target.value })}
        />
      </label>
      <label className="label">
        Department (optional)
        <input
          maxLength={100}
          className="field mt-1 font-normal"
          value={value.department}
          onChange={(e) => onChange({ ...value, department: e.target.value })}
        />
      </label>
    </div>
    <label className="label">
      Job description
      <textarea
        required
        minLength={20}
        rows={10}
        className="field mt-1 font-normal"
        value={value.raw_text}
        onChange={(e) => onChange({ ...value, raw_text: e.target.value })}
      />
    </label>
  </div>
);

const STEPS = ["Description", "Requirements", "Resumes"];

export const JobNewScreen: React.FC = () => {
  const client = useQueryClient();
  const { showToast } = useToast();
  const [step, setStep] = useState(0);
  const [details, setDetails] = useState<Details>({ title: "", department: "", raw_text: "" });
  const [readFrom, setReadFrom] = useState("");
  const [requirements, setRequirements] = useState<Requirements>(NO_REQUIREMENTS);
  const [files, setFiles] = useState<File[]>([]);
  // Kept when the upload fails, so trying again does not create the job twice.
  const [job, setJob] = useState<JobResponse | null>(null);
  const [skipped, setSkipped] = useState<SkippedFile[]>([]);
  const [busy, setBusy] = useState(false);

  const attempt = async (work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
    } catch (error) {
      showToast(errorText(error), "error");
    } finally {
      setBusy(false);
    }
  };

  const read = () =>
    attempt(async () => {
      // Going back without changing the text keeps the corrections.
      if (readFrom !== details.raw_text) {
        setRequirements(toForm(await api.readRequirements(details.raw_text)));
        setReadFrom(details.raw_text);
      }
      setStep(1);
    });

  const finish = () =>
    attempt(async () => {
      const saved = job ?? (await api.createJob({ ...details, ...fromForm(requirements) }));
      setJob(saved);
      let refused: SkippedFile[] = [];
      if (files.length) refused = (await api.uploadResumes(saved.id, files)).skipped;
      await client.invalidateQueries({ queryKey: ["jobs"] });
      if (refused.length) {
        setFiles([]);
        setSkipped(refused);
      } else navigate(files.length ? `/jobs/${saved.id}/candidates` : `/jobs/${saved.id}`);
    });

  return (
    <Page title="Create job">
      <ol className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        {STEPS.map((name, i) => (
          <li
            key={name}
            aria-current={i === step ? "step" : undefined}
            className={i === step ? "font-semibold text-accent" : "text-muted"}
          >
            {i + 1}. {name}
          </li>
        ))}
      </ol>
      <div className="max-w-3xl">
        {step === 0 && (
          <Section title="Describe the job">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void read();
              }}
            >
              <DetailFields value={details} onChange={setDetails} />
              <div className="mt-5 flex justify-end gap-2">
                <ButtonLink variant="secondary" href="/jobs">
                  Cancel
                </ButtonLink>
                <Button type="submit" busy={busy}>
                  Read requirements
                </Button>
              </div>
            </form>
          </Section>
        )}
        {step === 1 && (
          <Section title="Check the requirements">
            <p className="mb-5 text-sm text-muted">
              This is what we read. Correct it: candidates are checked against this list, not against the text.
            </p>
            <RequirementsEditor value={requirements} onChange={setRequirements} />
            <div className="mt-6 flex justify-between gap-2">
              <Button variant="secondary" onClick={() => setStep(0)}>
                Back
              </Button>
              <Button onClick={() => setStep(2)}>Next: resumes</Button>
            </div>
          </Section>
        )}
        {step === 2 && (
          <Section title="Add resumes">
            {skipped.length > 0 ? (
              <div className="space-y-4">
                <Notice>
                  <p className="font-medium">The job is saved. These files were not added:</p>
                  <SkippedFiles skipped={skipped} />
                </Notice>
                <ButtonLink href={`/jobs/${job!.id}/candidates`}>Go to candidates</ButtonLink>
              </div>
            ) : (
              <>
                <p className="mb-4 text-sm text-muted">You can also do this later.</p>
                <ResumePicker files={files} onChange={setFiles} />
                <div className="mt-6 flex justify-between gap-2">
                  <Button variant="secondary" onClick={() => setStep(1)} disabled={!!job}>
                    Back
                  </Button>
                  <Button onClick={() => void finish()} busy={busy}>
                    {files.length ? "Create job and check resumes" : "Create job"}
                  </Button>
                </div>
              </>
            )}
          </Section>
        )}
      </div>
    </Page>
  );
};

const EditForm: React.FC<{ job: JobResponse }> = ({ job }) => {
  const original = toForm(job.requirements_json, job.weights_json);
  const [details, setDetails] = useState<Details>({
    title: job.title,
    department: job.department,
    raw_text: job.raw_text,
  });
  const [requirements, setRequirements] = useState(original);
  const [deleting, setDeleting] = useState(false);
  const back = () => navigate(`/jobs/${job.id}`);
  const save = useAction(
    () =>
      api.updateJob(job.id, {
        ...details,
        // Untouched requirements are left out, so nobody is checked again for a new title.
        ...(JSON.stringify(requirements) === JSON.stringify(original) ? {} : fromForm(requirements)),
      }),
    { refresh: [["jobs"]], done: "Job saved", onDone: back }
  );
  const setStatus = useAction((status: "active" | "closed") => api.updateJob(job.id, { status }), {
    refresh: [["jobs"]],
  });
  const remove = useAction(() => api.deleteJob(job.id), {
    done: "Job deleted",
    onDone: () => navigate("/jobs", { replace: true }),
    refresh: [["emails"]],
  });

  return (
    <div className="max-w-3xl space-y-6">
      <form
        className="space-y-6"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(undefined);
        }}
      >
        <Section title="Description">
          <DetailFields value={details} onChange={setDetails} />
        </Section>
        <Section title="Requirements">
          <RequirementsEditor value={requirements} onChange={setRequirements} />
        </Section>
        <div className="flex flex-wrap items-center justify-end gap-2">
          {job.applicants_count > 0 && (
            <p className="mr-auto text-sm text-muted">Changed requirements check all candidates again.</p>
          )}
          <Button variant="secondary" onClick={back}>
            Cancel
          </Button>
          <Button type="submit" busy={save.isPending}>
            Save
          </Button>
        </div>
      </form>
      <Section title={job.status === "closed" ? "Reopen or delete" : "Close or delete"}>
        <p className="mb-4 text-sm text-muted">
          A closed job keeps its candidates and leaves the main list. Deleting erases every candidate in it.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            busy={setStatus.isPending}
            onClick={() => setStatus.mutate(job.status === "closed" ? "active" : "closed")}
          >
            {job.status === "closed" ? "Reopen job" : "Close job"}
          </Button>
          <Button variant="danger" onClick={() => setDeleting(true)}>
            Delete job
          </Button>
        </div>
      </Section>
      {deleting && (
        <Confirm
          danger
          title={`Delete ${job.title}?`}
          text={`This erases the job and all ${job.applicants_count} candidates in it, with their files, notes and emails. It cannot be undone.`}
          action="Delete everything"
          onConfirm={() => remove.mutateAsync(undefined)}
          onClose={() => setDeleting(false)}
        />
      )}
    </div>
  );
};

export const JobEditScreen: React.FC<{ route: Route }> = ({ route }) => (
  <Page title="Edit job">
    <Loaded query={useJob(route.jobId)} what="job">
      {(job) => <EditForm key={job.id} job={job} />}
    </Loaded>
  </Page>
);
