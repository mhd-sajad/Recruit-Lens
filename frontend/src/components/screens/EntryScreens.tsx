import React, { useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { errorText } from "../../lib/api";
import { Link, navigate, safeReturnTo, type Route } from "../../lib/router";
import { BrandLogo } from "../common/BrandLogo";
import { Button, ButtonLink } from "../common/Button";
import { Notice } from "../common/StateViews";

const Frame: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <main className="flex min-h-screen flex-col items-center justify-center gap-6 p-4">
    <Link href="/" aria-label="Recruit Lens home">
      <BrandLogo className="text-3xl" />
    </Link>
    <div className="card w-full max-w-sm p-6">{children}</div>
  </main>
);

export const LoginScreen: React.FC<{ route: Route }> = ({ route }) => {
  const { login } = useAuth();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await login({ email: String(form.get("email")).trim(), password: String(form.get("password")) });
      navigate(safeReturnTo(route.query.get("returnTo")), { replace: true });
    } catch (problem) {
      setError(errorText(problem));
      setBusy(false);
    }
  };

  return (
    <Frame>
      <h1 className="text-xl font-semibold">Sign in</h1>
      <p className="mt-1 mb-5 text-sm text-muted">An administrator creates your account.</p>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice tone="bad">{error}</Notice>}
        <label className="label">
          Email address
          <input name="email" type="email" autoComplete="username" required autoFocus className="field mt-1 font-normal" />
        </label>
        <label className="label">
          Password
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            required
            className="field mt-1 font-normal"
          />
        </label>
        <Button type="submit" busy={busy} className="w-full">
          Sign in
        </Button>
      </form>
    </Frame>
  );
};

export const SessionExpiredScreen: React.FC<{ route: Route }> = ({ route }) => (
  <Frame>
    <h1 className="text-xl font-semibold">Please sign in again</h1>
    <p className="mt-1 mb-5 text-sm text-muted">Your session has ended. You will come back to the same page.</p>
    <ButtonLink
      href={`/login?returnTo=${encodeURIComponent(safeReturnTo(route.query.get("returnTo")))}`}
      className="w-full"
    >
      Sign in
    </ButtonLink>
  </Frame>
);
