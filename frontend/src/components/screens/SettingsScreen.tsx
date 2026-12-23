import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../../context/AuthContext";
import { api } from "../../lib/api";
import { day } from "../../lib/labels";
import { useAction } from "../../lib/queries";
import type { UserResponse } from "../../types/api";
import { Button } from "../common/Button";
import { Modal } from "../common/Modal";
import { Pill } from "../common/Marks";
import { Page, Section } from "../common/Page";
import { Loaded } from "../common/StateViews";

const PASSWORD_RULE = "At least 8 characters with a capital, a small letter, a number and a sign.";

const Switch: React.FC<{ label: string; text: string; on: boolean; busy?: boolean; onChange: (on: boolean) => void }> = ({
  label,
  text,
  on,
  busy,
  onChange,
}) => (
  <label className="flex items-center justify-between gap-6 py-3 text-sm">
    <span>
      <span className="block font-medium">{label}</span>
      <span className="text-muted">{text}</span>
    </span>
    <input
      type="checkbox"
      role="switch"
      className="peer sr-only"
      checked={on}
      disabled={busy}
      onChange={(e) => onChange(e.target.checked)}
    />
    <span
      aria-hidden
      className="flex h-6 w-11 shrink-0 items-center rounded-full bg-field p-0.5 transition-colors peer-checked:bg-blue-600 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent peer-checked:[&>span]:translate-x-5"
    >
      <span className="h-5 w-5 rounded-full bg-white transition-transform" />
    </span>
  </label>
);

const NewPassword: React.FC<{ label?: string; name?: string }> = ({ label = "New password", name = "password" }) => (
  <label className="label">
    {label}
    <input
      name={name}
      type="password"
      required
      minLength={8}
      maxLength={128}
      autoComplete="new-password"
      className="field mt-1 font-normal"
    />
    <span className="mt-1 block text-xs font-normal text-muted">{PASSWORD_RULE}</span>
  </label>
);

const PasswordForm: React.FC = () => {
  const change = useAction(api.changePassword, { done: "Password changed. Other devices have to sign in again." });
  return (
    <form
      className="max-w-sm space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const data = new FormData(form);
        change.mutate(
          { current_password: String(data.get("current")), new_password: String(data.get("password")) },
          { onSuccess: () => form.reset() }
        );
      }}
    >
      <label className="label">
        Current password
        <input name="current" type="password" required autoComplete="current-password" className="field mt-1 font-normal" />
      </label>
      <NewPassword />
      <Button type="submit" variant="secondary" busy={change.isPending}>
        Change password
      </Button>
    </form>
  );
};

const Users: React.FC<{ me: UserResponse }> = ({ me }) => {
  const users = useQuery({ queryKey: ["users"], queryFn: api.users });
  const [open, setOpen] = useState<"new" | UserResponse | null>(null);
  const close = () => setOpen(null);
  const refresh = [["users"]];
  const create = useAction(api.createUser, { refresh, done: "Account created", onDone: close });
  const update = useAction(
    ({ id, ...body }: { id: string; role?: string; is_active?: boolean; password?: string }) => api.updateUser(id, body),
    { refresh, done: "Account changed", onDone: close }
  );

  return (
    <Section title="Accounts" aside={<Button onClick={() => setOpen("new")}>Add account</Button>}>
      <p className="mb-3 text-sm text-muted">Each account sees only its own jobs and candidates.</p>
      <Loaded query={users}>
        {(all) => (
          <ul className="divide-y text-sm">
            {all.map((u) => (
              <li key={u.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                <span className="min-w-48 flex-1">
                  <span className="block font-medium">{u.full_name || u.email}</span>
                  <span className="text-muted">
                    {u.email}, since {day(u.created_at)}
                  </span>
                </span>
                {!u.is_active && <Pill tone="warn">Switched off</Pill>}
                {u.id === me.id ? (
                  <Pill>You, {u.role}</Pill>
                ) : (
                  <>
                    <select
                      aria-label={`Role of ${u.email}`}
                      className="field w-auto py-1"
                      value={u.role}
                      onChange={(e) => update.mutate({ id: u.id, role: e.target.value })}
                    >
                      <option value="recruiter">Recruiter</option>
                      <option value="admin">Admin</option>
                      {u.role === "reviewer" && <option value="reviewer">Reviewer</option>}
                    </select>
                    <Button variant="ghost" onClick={() => setOpen(u)}>
                      New password
                    </Button>
                    <Button variant="ghost" onClick={() => update.mutate({ id: u.id, is_active: !u.is_active })}>
                      {u.is_active ? "Switch off" : "Switch on"}
                    </Button>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
      {open && (
        <Modal title={open === "new" ? "Add account" : `New password for ${open.email}`} onClose={close}>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              const text = (name: string) => String(data.get(name));
              if (open === "new")
                create.mutate({
                  email: text("email").trim(),
                  full_name: text("name").trim(),
                  role: text("role"),
                  password: text("password"),
                });
              else update.mutate({ id: open.id, password: text("password") });
            }}
          >
            {open === "new" && (
              <>
                <label className="label">
                  Name
                  <input name="name" maxLength={100} className="field mt-1 font-normal" autoComplete="off" />
                </label>
                <label className="label">
                  Email address
                  <input name="email" type="email" required className="field mt-1 font-normal" autoComplete="off" />
                </label>
                <label className="label">
                  Role
                  <select name="role" className="field mt-1 font-normal">
                    <option value="recruiter">Recruiter</option>
                    <option value="admin">Admin, can also manage accounts</option>
                  </select>
                </label>
              </>
            )}
            <NewPassword label={open === "new" ? "First password" : "New password"} />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={close}>
                Cancel
              </Button>
              <Button type="submit" busy={create.isPending || update.isPending}>
                Save
              </Button>
            </div>
          </form>
        </Modal>
      )}
    </Section>
  );
};

export const SettingsScreen: React.FC = () => {
  const { user, isBlind, setBlind, isDark, setDark } = useAuth();
  const blind = useAction(setBlind);
  return (
    <Page title="Settings">
      <div className="max-w-3xl space-y-6">
        <Section title="Reviewing">
          <div className="-my-3 divide-y">
            <Switch
              label="Blind review"
              text="Hide names, contact details and original files. Exports and quotes are cleaned too."
              on={isBlind}
              busy={blind.isPending}
              onChange={(on) => blind.mutate(on)}
            />
            <Switch label="Dark colours" text="Saved in this browser." on={isDark} onChange={setDark} />
          </div>
        </Section>
        {user?.role === "admin" && <Users me={user} />}
        <Section title="Your password">
          <PasswordForm />
        </Section>
      </div>
    </Page>
  );
};
