import React, { createContext, useContext, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, clearSession, hasSession, saveSession, SESSION_ENDED } from "../lib/api";
import { currentPath, isPublic, navigate, parsePath } from "../lib/router";
import type { UserLoginRequest, UserResponse } from "../types/api";

interface Auth {
  user: UserResponse | null;
  isLoading: boolean;
  /** The server could not be asked who is signed in, which is not the same as being signed out. */
  isOffline: boolean;
  isBlind: boolean;
  canEdit: boolean;
  isDark: boolean;
  setBlind: (on: boolean) => Promise<void>;
  setDark: (on: boolean) => void;
  login: (credentials: UserLoginRequest) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<Auth | null>(null);

/** Set before the first paint, so the page does not flash in the wrong colours. */
export function savedTheme(): boolean {
  const saved = localStorage.getItem("theme");
  return saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const client = useQueryClient();
  const [signedIn, setSignedIn] = useState(hasSession);
  const [isDark, setIsDark] = useState(savedTheme);
  const me = useQuery({ queryKey: ["me"], queryFn: api.me, enabled: signedIn });
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings, enabled: signedIn });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
    localStorage.setItem("theme", isDark ? "dark" : "light");
  }, [isDark]);

  useEffect(() => {
    const ended = () => {
      setSignedIn(false);
      client.clear();
      if (!isPublic(parsePath(window.location.pathname).page)) {
        navigate(`/session-expired?returnTo=${encodeURIComponent(currentPath())}`, { replace: true });
      }
    };
    window.addEventListener(SESSION_ENDED, ended);
    return () => window.removeEventListener(SESSION_ENDED, ended);
  }, [client]);

  const user = (signedIn && me.data) || null;
  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading: signedIn && (me.isPending || settings.isPending),
        isOffline: signedIn && me.isError,
        isBlind: settings.data?.blind_mode_enabled ?? false,
        canEdit: !!user && user.role !== "reviewer",
        isDark,
        setBlind: async (on) => {
          client.setQueryData(["settings"], await api.saveSettings({ blind_mode_enabled: on }));
          // Everything on screen may hold names, so nothing from before is kept.
          await client.resetQueries({ predicate: (q) => !["me", "settings"].includes(String(q.queryKey[0])) });
        },
        setDark: setIsDark,
        login: async (credentials) => {
          saveSession(await api.login(credentials));
          client.clear();
          setSignedIn(true);
        },
        logout: () => {
          void api.logout().catch(() => {});
          clearSession();
          sessionStorage.clear(); // interview answers that were not saved
          setSignedIn(false);
          client.clear();
          navigate("/login");
        },
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used within an AuthProvider");
  return auth;
}
