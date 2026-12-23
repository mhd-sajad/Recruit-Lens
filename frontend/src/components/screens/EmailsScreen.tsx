import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../../context/AuthContext";
import { api, ApiError } from "../../lib/api";
import { emailTypeName, moment } from "../../lib/labels";
import { useAction, useEmails } from "../../lib/queries";
import { Link, navigate, type Route } from "../../lib/router";
import type { EmailResponse } from "../../types/api";
import { Button, ButtonLink } from "../common/Button";
import { Confirm } from "../common/Confirm";
import { Pill } from "../common/Marks";
import { Page } from "../common/Page";
import { Empty, Loaded, Notice } from "../common/StateViews";
import { useToast } from "../common/Toast";

const STATUS: Record<string, [string, "plain" | "info" | "good" | "bad"]> = {
  draft: ["Draft", "plain"],
  approved: ["Approved", "info"],
  sending: ["Sending", "info"],
  sent: ["Sent", "good"],
  failed: ["Not sent", "bad"],
};
const StatusPill: React.FC<{ status: string }> = ({ status }) => {
  const [name, tone] = STATUS[status] ?? [status, "plain" as const];
  return <Pill tone={tone}>{name}</Pill>;
};

const Editor: React.FC<{ email: EmailResponse; canSend: boolean }> = ({ email, canSend }) => {
  const { canEdit } = useAuth();
  const { showToast } = useToast();
  const [text, setText] = useState({
    recipient_email: email.recipient_email,
    subject: email.subject,
    body: email.body,
  });
  const [confirming, setConfirming] = useState<"send" | "delete" | null>(null);
  const isFinal = email.status === "sent" || email.status === "sending";
  const changed =
    text.recipient_email !== email.recipient_email || text.subject !== email.subject || text.body !== email.body;

  const refresh = [["emails"]];
  const save = useAction(() => api.updateEmail(email.id, text), { refresh, done: "Draft saved" });
  const approve = useAction(
    async () => {
      // A failed email goes back to draft first, because approval is for a draft.
      if (changed || email.status === "failed") await api.updateEmail(email.id, text);
      return api.approveEmail(email.id);
    },
    { refresh, done: "Approved. It has not been sent yet." }
  );
  const send = useAction(() => api.sendEmail(email.id), {
    refresh,
    onDone: (sent) =>
      showToast(
        sent.status === "sent" ? "Email sent" : (sent.error_message ?? "The email was not sent"),
        sent.status === "sent" ? "success" : "error"
      ),
  });
  const remove = useAction(() => api.deleteEmail(email.id), {
    refresh,
    done: "Draft deleted",
    onDone: () => navigate("/emails", { replace: true }),
  });
  const copy = () =>
    navigator.clipboard.writeText(`${text.subject}\n\n${text.body}`).then(
      () => showToast("Copied", "success"),
      () => showToast("The browser did not allow copying. Select the text instead.", "error")
    );

  return (
    <>
    <form
      className="card space-y-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        approve.mutate(undefined);
      }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">
            {emailTypeName(email.email_type)} for{" "}
            <Link href={`/jobs/${email.job_id}/candidates/${email.evaluation_id}`} className="link">
              {email.candidate_name}
            </Link>
          </h2>
          <p className="text-sm text-muted">{email.job_title}</p>
        </div>
        <StatusPill status={email.status} />
      </div>
      {email.error_message && <Notice tone="bad">{email.error_message}</Notice>}
      <fieldset disabled={!canEdit || isFinal} className="space-y-4">
        <label className="label">
          To
          <input
            type="email"
            required
            maxLength={255}
            className="field mt-1 font-normal"
            value={text.recipient_email}
            onChange={(e) => setText({ ...text, recipient_email: e.target.value })}
          />
        </label>
        <label className="label">
          Subject
          <input
            required
            maxLength={255}
            className="field mt-1 font-normal"
            value={text.subject}
            onChange={(e) => setText({ ...text, subject: e.target.value })}
          />
        </label>
        <label className="label">
          Message
          <textarea
            required
            rows={12}
            maxLength={20000}
            className="field mt-1 font-normal"
            value={text.body}
            onChange={(e) => setText({ ...text, body: e.target.value })}
          />
        </label>
      </fieldset>
      {isFinal ? (
        email.sent_at && <p className="text-sm text-muted">Sent {moment(email.sent_at)}</p>
      ) : (
        canEdit && (
          <div className="flex flex-wrap items-center gap-2">
            {changed && email.status === "approved" && (
              <p className="w-full text-sm text-warn">You changed an approved email, so it needs a new approval.</p>
            )}
            {email.status === "approved" && !changed ? (
              <Button disabled={!canSend} busy={send.isPending} onClick={() => setConfirming("send")}>
                Send
              </Button>
            ) : (
              <Button type="submit" busy={approve.isPending}>
                Approve
              </Button>
            )}
            {changed && (
              <Button variant="secondary" busy={save.isPending} onClick={() => save.mutate(undefined)}>
                Save draft
              </Button>
            )}
            <Button variant="secondary" onClick={() => void copy()}>
              Copy text
            </Button>
            <Button variant="ghost" className="ml-auto" onClick={() => setConfirming("delete")}>
              Delete
            </Button>
          </div>
        )
      )}
    </form>
      {confirming === "send" && (
        <Confirm
          title="Send this email?"
          text={`It goes to ${email.recipient_email} now and cannot be taken back.`}
          action="Send"
          onConfirm={() => send.mutateAsync(undefined)}
          onClose={() => setConfirming(null)}
        />
      )}
      {confirming === "delete" && (
        <Confirm
          danger
          title="Delete this draft?"
          text="The text cannot be restored."
          action="Delete"
          onConfirm={() => remove.mutateAsync(undefined)}
          onClose={() => setConfirming(null)}
        />
      )}
    </>
  );
};

export const EmailsScreen: React.FC<{ route: Route }> = ({ route }) => {
  const emails = useEmails();
  const { isBlind } = useAuth();
  const settings = useQuery({ queryKey: ["email-settings"], queryFn: api.emailSettings, enabled: !isBlind }).data;
  const blocked = isBlind || (emails.error instanceof ApiError && emails.error.status === 409);

  return (
    <Page title="Email Center" text="Nothing is sent until you approve the text and press Send.">
      {blocked ? (
        <Empty title="Emails are closed during blind review" text="Writing to someone shows who they are.">
          <ButtonLink href="/settings">Open settings</ButtonLink>
        </Empty>
      ) : (
        <Loaded query={emails}>
          {(all) => {
            const selected = all.find((e) => e.id === route.query.get("id")) ?? all[0];
            return (
              <>
                {settings && !settings.can_send && (
                  <Notice tone="info">
                    Sending is off on this server. You can write, approve and copy emails. To send from here, an
                    administrator adds a mail server to the settings file.
                  </Notice>
                )}
                {!selected ? (
                  <Empty title="No emails yet" text="Open a candidate and choose the kind of email to write." />
                ) : (
                  <div className="grid items-start gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
                    <ul className="card max-h-[70vh] divide-y overflow-y-auto">
                      {all.map((e) => (
                        <li key={e.id}>
                          <Link
                            href={`/emails?id=${e.id}`}
                            aria-current={e.id === selected.id ? "true" : undefined}
                            className={`block space-y-1 p-3 text-sm ${e.id === selected.id ? "bg-accent-soft" : "hover:bg-subtle"}`}
                          >
                            <span className="flex items-center justify-between gap-2">
                              <span className="truncate font-medium">{e.candidate_name}</span>
                              <StatusPill status={e.status} />
                            </span>
                            <span className="block truncate text-muted">
                              {emailTypeName(e.email_type)}, {e.job_title}
                            </span>
                          </Link>
                        </li>
                      ))}
                    </ul>
                    <div className="space-y-3">
                      <Editor key={selected.id} email={selected} canSend={!!settings?.can_send} />
                      {settings?.can_send && (
                        <p className="text-sm text-muted">
                          Sent from {settings.from_address}. {settings.sent_today} of {settings.daily_limit} sent today.
                        </p>
                      )}
                    </div>
                  </div>
                )}
              </>
            );
          }}
        </Loaded>
      )}
    </Page>
  );
};
