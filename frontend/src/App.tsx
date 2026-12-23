import React, { Component, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Button } from "./components/common/Button";
import { Loading, NotFound } from "./components/common/StateViews";
import { ToastProvider } from "./components/common/Toast";
import { Shell } from "./components/layout/Shell";
import { AuditScreen } from "./components/screens/AuditScreen";
import { CandidatesAddScreen } from "./components/screens/CandidatesAddScreen";
import { CandidateScreen } from "./components/screens/CandidateScreen";
import { CandidatesScreen } from "./components/screens/CandidatesScreen";
import { CompareScreen } from "./components/screens/CompareScreen";
import { EmailsScreen } from "./components/screens/EmailsScreen";
import { LoginScreen, SessionExpiredScreen } from "./components/screens/EntryScreens";
import { InterviewScreen } from "./components/screens/InterviewScreen";
import { JobEditScreen, JobNewScreen } from "./components/screens/JobFormScreens";
import { JobOverviewScreen } from "./components/screens/JobOverviewScreen";
import { JobsScreen } from "./components/screens/JobsScreen";
import { PipelineScreen } from "./components/screens/PipelineScreen";
import { HomeScreen, HowItWorksScreen } from "./components/screens/PublicScreens";
import { SettingsScreen } from "./components/screens/SettingsScreen";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ApiError } from "./lib/api";
import { currentPath, isPublic, navigate, useRoute, type PageName, type Route } from "./lib/router";

const SCREENS: Record<PageName, React.FC<{ route: Route }>> = {
  home: HomeScreen,
  howItWorks: HowItWorksScreen,
  login: LoginScreen,
  sessionExpired: SessionExpiredScreen,
  jobs: JobsScreen,
  jobNew: JobNewScreen,
  job: JobOverviewScreen,
  jobEdit: JobEditScreen,
  candidates: CandidatesScreen,
  candidatesAdd: CandidatesAddScreen,
  compare: CompareScreen,
  candidate: CandidateScreen,
  interview: InterviewScreen,
  pipeline: PipelineScreen,
  emails: EmailsScreen,
  audit: AuditScreen,
  settings: SettingsScreen,
  notFound: () => <NotFound />,
};

/** React shows an empty page when a screen crashes, unless something catches it. */
class CrashScreen extends Component<{ children: React.ReactNode }, { crashed: boolean }> {
  state = { crashed: false };
  static getDerivedStateFromError() {
    return { crashed: true };
  }
  render() {
    if (!this.state.crashed) return this.props.children;
    return (
      <div role="alert" className="flex min-h-screen flex-col items-center justify-center gap-4 text-sm">
        This page stopped working. Your saved work is safe.
        <Button onClick={() => window.location.reload()}>Reload the page</Button>
      </div>
    );
  }
}

const Pages: React.FC = () => {
  const route = useRoute();
  const { user, isLoading, isOffline } = useAuth();
  const Screen = SCREENS[route.page];
  const mustSignIn = !user && !isLoading && !isOffline && !isPublic(route.page);

  useEffect(() => {
    if (mustSignIn) navigate(`/login?returnTo=${encodeURIComponent(currentPath())}`, { replace: true });
  }, [mustSignIn]);

  if (isPublic(route.page)) return <Screen route={route} />;
  if (isOffline)
    return (
      <div role="alert" className="flex min-h-screen flex-col items-center justify-center gap-4 text-sm">
        The server cannot be reached.
        <Button onClick={() => window.location.reload()}>Try again</Button>
      </div>
    );
  if (!user) return <Loading />;
  return (
    <Shell route={route}>
      {/* A new job or candidate starts with fresh tabs and forms. */}
      <Screen key={`${route.page}-${route.jobId}-${route.candidateId}`} route={route} />
    </Shell>
  );
};

export const App: React.FC = () => {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 5_000,
            // Asking again helps when the server was away, not when it said no.
            retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status < 500),
          },
        },
      })
  );
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AuthProvider>
          <CrashScreen>
            <Pages />
          </CrashScreen>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
};
