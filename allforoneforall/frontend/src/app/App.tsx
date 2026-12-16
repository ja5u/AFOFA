import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { AccountModal } from "../features/accounts/components/AccountModal";
import { HomeLanding } from "../features/search/components/HomeLanding";
import { getHealth, type ApiHealth } from "../shared/api/health";
import { createSearch, deleteSession, listSavedSessions, mapSession, type GraphPage } from "../shared/api/assistant";
import { AppHeader } from "../shared/layout/AppHeader";
import type { SavedSession, SearchCondition, UserProfile } from "../shared/types/product";

import { authRequest, saveWork, type AuthState } from "../shared/api/assistant";

const LoginPage = lazy(() => import("../features/accounts/components/LoginPage").then(m => ({ default: m.LoginPage })));
const SearchPage = lazy(() => import("../features/search/pages/SearchPage").then(m => ({ default: m.SearchPage })));
const StreetFlyingPapers = lazy(() => import("../features/product-graph/components/StreetFlyingPapers").then(m => ({ default: m.StreetFlyingPapers })));

const emptyProfile: UserProfile = { name: "", email: "", role: "", teamSize: "", focusPreference: "" };

export function App() {
  const authChannel = useRef<BroadcastChannel | null>(null);
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [failed, setFailed] = useState(false);
  const [pendingQuery, setPendingQuery] = useState<string | null>(null);
  const [tempMinutesLeft, setTempMinutesLeft] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    authRequest("session").then(session => {
      if (active) setAuth(session);
    }).catch(() => active && setFailed(true));
    const channel = new BroadcastChannel("afofa-auth");
    authChannel.current = channel;
    const reset = () => window.location.reload();
    channel.onmessage = reset;
    window.addEventListener("afofa-session-invalid", reset);
    return () => {
      active = false;
      channel.close();
      window.removeEventListener("afofa-session-invalid", reset);
    };
  }, []);

  useEffect(() => {
    const remaining = auth?.account?.remainingMs;
    if (remaining == null) { setTempMinutesLeft(null); return; }
    const end = Date.now() + remaining;
    function tick() {
      const left = end - Date.now();
      if (left <= 0) {
        setAuth({ account: null });
        setPendingQuery(null);
        window.location.hash = "login";
      } else setTempMinutesLeft(Math.ceil(left / 60000));
    }
    tick();
    const timer = window.setInterval(tick, 1000);
    const deadline = window.setTimeout(tick, remaining + 10);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(timer);
      clearTimeout(deadline);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [auth?.account]);

  function changeAccount(next: AuthState) {
    if (!next.account) setPendingQuery(null);
    window.history.replaceState(null, "", location.pathname + location.search + (next.account ? "" : "#login"));
    setAuth(next);
    authChannel.current?.postMessage("changed");
  }
  if (failed) return <main className="main-content">Unable to reach the server. <button onClick={() => location.reload()}>Retry</button></main>;
  if (!auth) return <main className="main-content">Loading workspace…</main>;
  return <>
    <WorkspaceApp key={auth.account?.id ?? "public"} account={auth.account} changeAccount={changeAccount}
      pendingQuery={pendingQuery} setPendingQuery={setPendingQuery} tempMinutesLeft={tempMinutesLeft} />
    {auth.credentials && <div className="modal-backdrop">
      <section className="modal-card guest-credentials" role="dialog" aria-modal="true" aria-label="Temporary credentials">
        <h2>Your temporary account</h2>
        <p>Save these credentials now. They expire at {new Date(auth.account!.expiresAt!).toLocaleTimeString()} even if you sign out.</p>
        <label className="profile-field">Username<input readOnly value={auth.credentials.username} onFocus={e => e.target.select()} /></label>
        <label className="profile-field">Password<input readOnly value={auth.credentials.password} onFocus={e => e.target.select()} /></label>
        <p>Other temporary users can see and edit the work in this shared workspace.</p>
        <button className="primary-button" autoFocus onClick={() => setAuth({account: auth.account})}>Open shared workspace</button>
      </section>
    </div>}
  </>;
}

function WorkspaceApp({account, changeAccount, pendingQuery, setPendingQuery, tempMinutesLeft}: {
  account: AuthState["account"];
  changeAccount: (next: AuthState) => void;
  pendingQuery: string | null;
  setPendingQuery: (query: string | null) => void;
  tempMinutesLeft: number | null;
}) {
  const authenticated = Boolean(account);
  const workspaceMode = account?.workspace ?? "personal";
  const [apiHealth, setApiHealth] = useState<ApiHealth>({ state: "checking" });
  const [notice, setNotice] = useState("");
  const [view, setView] = useState<"login" | "home" | "workspace">(() => {
    if (location.hash === "#login" && !account) return "login";
    if (location.hash === "#workspace" && account) return "workspace";
    return "home";
  });
  const [initialQuery, setInitialQuery] = useState("");
  const [accountOpen, setAccountOpen] = useState(false);
  const [sessions, setSessions] = useState<SavedSession[]>([]);
  const [initialGraphsBySession, setInitialGraphsBySession] = useState<Record<string, Record<string, GraphPage>>>({});
  const [profile, setProfile] = useState<UserProfile>(account?.profile ?? emptyProfile);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getHealth()
      .then((health) => active && setApiHealth({ state: "online", name: health.application }))
      .catch(() => active && setApiHealth({ state: "offline" }));
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!authenticated) {
      setSessions([]);
      setActiveSessionId(null);
      return;
    }
    let active = true;
    listSavedSessions(workspaceMode)
      .then((saved) => {
        if (!active) return;
        setSessions((current) => {
          const savedIds = new Set(saved.map((session) => session.id));
          const unsaved = current.filter(
            (session) => session.workspace === workspaceMode && !savedIds.has(session.id),
          );
          return [...unsaved, ...saved];
        });
        setActiveSessionId((current) => current ?? saved[0]?.id ?? null);
      })
      .catch(() => active && setSessions([]));
    return () => { active = false; };
  }, [authenticated, workspaceMode]);

  useEffect(() => {
    const syncFromHash = () => {
      if (window.location.hash === "#login" && !authenticated) {
        setView("login");
      } else if (window.location.hash === "#workspace") {
        setView(authenticated ? "workspace" : "login");
      } else {
        setView("home");
      }
    };
    window.addEventListener("hashchange", syncFromHash);
    return () => window.removeEventListener("hashchange", syncFromHash);
  }, [authenticated]);

  const visibleSessions = sessions.filter((s) => s.workspace === workspaceMode);
  const activeSession =
    visibleSessions.find((s) => s.id === activeSessionId) ?? visibleSessions[0] ?? null;

  const compareIds = activeSession?.compareIds ?? [];

  function goToWorkspaceHash() {
    setView("workspace");
    if (window.location.hash !== "#workspace") {
      window.location.hash = "#workspace";
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function handleDeleteSession(session: SavedSession) {
    await deleteSession(session);
    setSessions((prev) => prev.filter((item) => item.id !== session.id));
    setInitialGraphsBySession((prev) => {
      const next = { ...prev };
      delete next[session.id];
      return next;
    });
    if (activeSession?.id === session.id) {
      setActiveSessionId(null);
      setInitialQuery("");
    }
  }

  async function handleConfirmAndBuildFromHome(payload: {
    originalQuery: string;
    confirmedQuery: string;
    categories: string[];
    conditions: SearchCondition[];
  }) {
    const created = await createSearch({
      original_query: payload.originalQuery,
      confirmed_query: payload.confirmedQuery,
      categories: payload.categories,
      conditions: payload.conditions,
    });
    handleSelectSession(mapSession(created.session), created.graphs);
  }

  function handleSearchFromHome(query: string) {
    if (!authenticated) {
      setPendingQuery(query);
      openLogin();
      return;
    }
    setPendingQuery(query);
  }

  function handleSelectSession(session: SavedSession, graphs?: Record<string, GraphPage>) {
    if (!authenticated) {
      openLogin();
      return;
    }
    setInitialGraphsBySession(graphs ? { [session.id]: graphs } : {});
    setSessions((previous) => {
      const local = previous.find((item) => item.id === session.id);
      const restored = { ...session, notes: local?.notes ?? session.notes,
        activeCategory: local?.activeCategory ?? session.activeCategory };
      return [restored, ...previous.filter((item) => item.id !== session.id)];
    });
    setActiveSessionId(session.id);
    setInitialQuery(session.confirmedQuery);
    goToWorkspaceHash();
  }

  function handleUpdateActiveSession(patch: Partial<SavedSession>) {
    if (!activeSession) return;
    const targetId = activeSession.id;
    if (patch.notes || patch.compareIds) {
      void saveWork(targetId, { notes: patch.notes, compare_ids: patch.compareIds })
        .catch(() => setNotice("Could not save your changes. Please retry."));
    }
    setSessions((prev) =>
      prev.map((s) => (s.id === targetId ? { ...s, ...patch } : s)),
    );
  }

  function openHome() {
    setView("home");
    if (window.location.hash) {
      window.history.pushState(null, "", window.location.pathname + window.location.search);
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function openLogin() {
    setView("login");
    if (window.location.hash !== "#login") {
      window.location.hash = "#login";
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleToggleCompare(productId: string) {
    const next = compareIds.includes(productId)
      ? compareIds.filter(id => id !== productId)
      : [...compareIds, productId].slice(0, 10);
    handleUpdateActiveSession({ compareIds: next });
  }

  const profileStats = {
    sessions: visibleSessions.length,
    chats: visibleSessions.reduce(
      (sum, s) =>
        sum + (s.chatMessages?.filter((m) => m.role === "user").length ?? s.qaCount),
      0,
    ),
    notes: visibleSessions.reduce((sum, s) => sum + (s.notes?.length ?? 0), 0),
  };

  async function handleSaveProfile(next: UserProfile) {
    const result = await authRequest("profile", next);
    setProfile(result.account!.profile);
  }

  async function handleLogin(payload: {name?: string; email: string; password: string}) {
    changeAccount(await authRequest(payload.name ? "register" : "login", payload));
  }

  async function handleContinueAsGuest() {
    changeAccount(await authRequest("temporary"));
  }

  async function handleSignOut() {
    try { changeAccount(await authRequest("logout")); }
    catch { setNotice("Sign out failed. Please try again."); }
  }

  return (
    <div className="app-shell">
      {notice && <div role="alert" className="auth-error">{notice}</div>}
      <Suspense fallback={<p className="main-content" role="status">Loading page…</p>}>
      {view === "login" ? (
        <LoginPage
          apiHealth={apiHealth.state}
          defaultEmail={profile.email}
          pendingQuery={pendingQuery}
          onBackHome={openHome}
          onLogin={handleLogin}
          onContinueAsGuest={handleContinueAsGuest}
        />
      ) : view === "home" || !authenticated ? (
        <HomeLanding
          apiHealth={apiHealth.state}
          authenticated={authenticated}
          profile={profile}
          workspaceMode={workspaceMode}
          tempMinutesLeft={tempMinutesLeft}
          sessions={visibleSessions}
          activeSessionId={activeSession?.id ?? null}
          pendingQuery={pendingQuery}
          onConsumePendingQuery={() => setPendingQuery(null)}
          onSelectSession={handleSelectSession}
          onDeleteSession={handleDeleteSession}
          onOpenAccount={() => setAccountOpen(true)}
          onOpenLogin={openLogin}
          onSubmitSearch={handleSearchFromHome}
          onConfirmAndBuild={handleConfirmAndBuildFromHome}
        />
      ) : (
        <>
          <StreetFlyingPapers />

          <AppHeader
            apiHealth={apiHealth.state}
            profile={profile}
            workspaceMode={workspaceMode}
            tempMinutesLeft={tempMinutesLeft}
            onOpenAccount={() => setAccountOpen(true)}
            onGoHome={openHome}
          />

          <main className="main-content">
            <SearchPage
              key={activeSession?.id ?? (initialQuery || "default")}
              initialQuery={initialQuery}
              session={activeSession}
              initialGraphs={activeSession ? initialGraphsBySession[activeSession.id] : undefined}
              tempMinutesLeft={tempMinutesLeft}
              compareIds={compareIds}
              onToggleCompare={handleToggleCompare}
              onUpdateSession={handleUpdateActiveSession}
              onGoHome={openHome}
              onSwitchToPersonal={handleSignOut}
            />
          </main>
        </>
      )}

      </Suspense>

      <AccountModal
        key={workspaceMode + profile.name + profile.email + (accountOpen ? "-open" : "-closed")}
        open={accountOpen}
        profile={profile}
        workspaceMode={workspaceMode}
        tempMinutesLeft={tempMinutesLeft}
        stats={profileStats}
        onClose={() => setAccountOpen(false)}
        onSaveProfile={handleSaveProfile}
        onSignOut={handleSignOut}
      />
    </div>
  );
}
