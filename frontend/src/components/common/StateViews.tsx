import React from "react";
import { AlertCircle, Loader2, TriangleAlert } from "lucide-react";
import { errorText } from "../../lib/api";
import { isMissing } from "../../lib/queries";
import { Button, ButtonLink } from "./Button";

export const Loading: React.FC<{ text?: string }> = ({ text = "Loading…" }) => (
  <div role="status" className="flex items-center justify-center gap-3 p-12 text-sm text-muted">
    <Loader2 size={20} className="animate-spin text-accent" aria-hidden />
    {text}
  </div>
);

export const Empty: React.FC<{ title: string; text?: string; children?: React.ReactNode }> = ({
  title,
  text,
  children,
}) => (
  <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed p-10 text-center">
    <p className="font-semibold">{title}</p>
    {text && <p className="max-w-md text-sm text-muted">{text}</p>}
    {children}
  </div>
);

export const Notice: React.FC<{ tone?: "warn" | "bad" | "info"; children: React.ReactNode }> = ({
  tone = "warn",
  children,
}) => (
  <div
    role={tone === "bad" ? "alert" : undefined}
    className={`flex items-start gap-2.5 rounded-lg p-3 text-sm ${
      { warn: "bg-warn-soft text-warn", bad: "bg-bad-soft text-bad", info: "bg-accent-soft text-accent" }[tone]
    }`}
  >
    <TriangleAlert size={17} className="mt-0.5 shrink-0" aria-hidden />
    <div className="min-w-0">{children}</div>
  </div>
);

export const NotFound: React.FC<{ what?: string }> = ({ what = "page" }) => (
  <div className="flex flex-col items-center gap-4 px-4 py-20 text-center">
    <h1 className="text-2xl font-semibold">This {what} was not found</h1>
    <p className="max-w-md text-sm text-muted">It may have been deleted, or it belongs to another account.</p>
    <ButtonLink href="/jobs">Go to jobs</ButtonLink>
  </div>
);

interface QueryLike<T> {
  data: T | undefined;
  error: unknown;
  refetch: () => unknown;
}

/** Shows waiting, missing and failed the same way everywhere, and the content once it is there. */
export function Loaded<T>({
  query,
  what,
  children,
}: {
  query: QueryLike<T>;
  what?: string;
  children: (data: T) => React.ReactNode;
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (!query.error) return <Loading />;
  if (isMissing(query.error)) return <NotFound what={what} />;
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border p-10 text-center">
      <AlertCircle className="text-bad" aria-hidden />
      <p className="text-sm">{errorText(query.error)}</p>
      <Button variant="secondary" onClick={() => query.refetch()}>
        Try again
      </Button>
    </div>
  );
}
