import React, { useState } from "react";
import { api } from "../../lib/api";
import { plural } from "../../lib/labels";
import { useAction } from "../../lib/queries";
import { navigate, type Route } from "../../lib/router";
import type { SkippedFile } from "../../types/api";
import { Button, ButtonLink } from "../common/Button";
import { Page } from "../common/Page";
import { ResumePicker, SkippedFiles } from "../common/ResumePicker";
import { Notice } from "../common/StateViews";

export const CandidatesAddScreen: React.FC<{ route: Route }> = ({ route }) => {
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<{ added: number; skipped: SkippedFile[] } | null>(null);
  const list = `/jobs/${route.jobId}/candidates`;
  const upload = useAction(() => api.uploadResumes(route.jobId, files), {
    refresh: [["jobs"], ["resumes"]],
    onDone: ({ resume_count, skipped }) => {
      setFiles([]);
      if (skipped.length) setResult({ added: resume_count, skipped });
      else navigate(list);
    },
  });

  return (
    <Page title="Add candidates" text="Each file is one candidate. Exact copies are skipped.">
      <div className="max-w-3xl space-y-4">
        {result && (
          <Notice>
            <p className="font-medium">{plural(result.added, "resume was", "resumes were")} added. These were not:</p>
            <SkippedFiles skipped={result.skipped} />
            <ButtonLink variant="secondary" href={list} className="mt-3">
              Go to candidates
            </ButtonLink>
          </Notice>
        )}
        <ResumePicker files={files} onChange={setFiles} />
        <div className="flex justify-end">
          <Button disabled={!files.length} busy={upload.isPending} onClick={() => upload.mutate(undefined)}>
            {files.length ? `Add ${plural(files.length, "resume")}` : "Add resumes"}
          </Button>
        </div>
      </div>
    </Page>
  );
};
