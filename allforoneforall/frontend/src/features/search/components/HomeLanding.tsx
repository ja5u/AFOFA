import { useEffect, useRef, useState, type FormEvent } from "react";
import { interpretQuery } from "../../../shared/api/assistant";
import type { ApiHealth } from "../../../shared/api/health";
import type { ParsedQueryDraft, SavedSession, SearchCondition, UserProfile } from "../../../shared/types/product";
import { getInitials } from "../../accounts/components/AccountModal";
import { FlyingProductPosters } from "./FlyingProductPosters";
import { InterpretationConfirmCard } from "./InterpretationConfirmCard";
import { NotebookScribe } from "./NotebookScribe";
import { SpotlightParticleField } from "./SpotlightParticleField";

type HomeLandingProps = {
  apiHealth: ApiHealth["state"];
  authenticated: boolean;
  profile: UserProfile;
  workspaceMode: "personal" | "temporary";
  tempMinutesLeft: number | null;
  sessions: SavedSession[];
  activeSessionId: string | null;
  pendingQuery?: string | null;
  onConsumePendingQuery?: () => void;
  onSelectSession: (session: SavedSession) => void;
  onDeleteSession: (session: SavedSession) => Promise<void>;
  onOpenAccount: () => void;
  onOpenLogin: () => void;
  onSubmitSearch: (query: string) => void;
  onConfirmAndBuild: (payload: {
    originalQuery: string;
    confirmedQuery: string;
    categories: string[];
    conditions: SearchCondition[];
  }) => Promise<void>;
};

const DYNAMIC_PROMPTS = [
  {
    lead: "Hey, are you stuck in choosing?",
    accent: "No worries — we will help you.",
  },
  {
    lead: "Too many software tabs open?",
    accent: "Tell us what you need in plain words.",
  },
  {
    lead: "Unsure which pricing or features fit?",
    accent: "We compare 1,001 categories for you.",
  },
  {
    lead: "Skip endless comparison spreadsheets.",
    accent: "Describe your workflow — we’ll map the best tools.",
  },
];

export function HomeLanding({
  apiHealth,
  authenticated,
  profile,
  workspaceMode,
  tempMinutesLeft,
  sessions,
  activeSessionId,
  pendingQuery,
  onConsumePendingQuery,
  onSelectSession,
  onDeleteSession,
  onOpenAccount,
  onOpenLogin,
  onSubmitSearch,
  onConfirmAndBuild,
}: HomeLandingProps) {
  const [phraseIdx, setPhraseIdx] = useState(0);
  const [charCount, setCharCount] = useState(0);
  const [phase, setPhase] = useState<"typing" | "pause" | "deleting">("typing");

  const [query, setQuery] = useState(pendingQuery ?? "");
  const [isFocused, setIsFocused] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [caretRatio, setCaretRatio] = useState(0);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState("");

  async function removeSession(session: SavedSession) {
    const scope = session.workspace === "temporary" ? " for everyone in the shared workspace" : "";
    if (deleting || !window.confirm(`Delete “${session.title}” and its chat history${scope}? This cannot be undone.`)) return;
    setDeleting(session.id);
    setDeleteError("");
    try {
      await onDeleteSession(session);
    } catch {
      setDeleteError("Could not delete the session. Please try again.");
    } finally {
      setDeleting(null);
    }
  }
  const [draft, setDraft] = useState<ParsedQueryDraft | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [buildingGraph, setBuildingGraph] = useState(false);
  const [aiError, setAiError] = useState("");
  const [pointerPos, setPointerPos] = useState<{ x: number | null; y: number | null }>({
    x: null,
    y: null,
  });
  const typingTimerRef = useRef<number | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const current = DYNAMIC_PROMPTS[phraseIdx];
  const fullSentence = `${current.lead} ${current.accent}`;

  // Smooth character-by-character typewriter loop
  useEffect(() => {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) {
      setCharCount(fullSentence.length);
      return;
    }

    let timeoutId = 0;
    if (phase === "typing") {
      if (charCount < fullSentence.length) {
        const nextChar = fullSentence[charCount];
        const delay = nextChar === "?" || nextChar === "—" ? 140 : 34;
        timeoutId = window.setTimeout(() => setCharCount((c) => c + 1), delay);
      } else {
        timeoutId = window.setTimeout(() => setPhase("pause"), 2200);
      }
    } else if (phase === "pause") {
      timeoutId = window.setTimeout(() => setPhase("deleting"), 250);
    } else {
      if (charCount > 0) {
        timeoutId = window.setTimeout(() => setCharCount((c) => c - 1), 16);
      } else {
        setPhraseIdx((prev) => (prev + 1) % DYNAMIC_PROMPTS.length);
        setPhase("typing");
      }
    }

    return () => window.clearTimeout(timeoutId);
  }, [charCount, phase, fullSentence]);

  useEffect(() => {
    if (!sessionsOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSessionsOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [sessionsOpen]);

  useEffect(() => {
    return () => {
      if (typingTimerRef.current) window.clearTimeout(typingTimerRef.current);
    };
  }, []);

  async function runHomeInterpret(cleaned: string) {
    if (aiBusy || buildingGraph) return;
    setDraft(null);
    setAiBusy(true);
    setAiError("");
    try {
      const result = await interpretQuery(cleaned, workspaceMode);
      if ("session" in result) {
        onSelectSession(result.session);
        return;
      }
      setDraft({
        originalQuery: result.original_query,
        correctedQuery: result.corrected_query,
        categories: result.categories,
        conditions: result.conditions,
      });
    } catch (error) {
      setAiError(error instanceof Error ? error.message : "Could not interpret this request.");
    } finally {
      setAiBusy(false);
      setSubmitted(false);
    }
  }

  useEffect(() => {
    if (!authenticated || !pendingQuery?.trim()) return;
    const queued = pendingQuery.trim();
    setQuery(queued);
    onConsumePendingQuery?.();
    void runHomeInterpret(queued);
  }, [authenticated, pendingQuery]);

  async function handleConfirmDraft(
    correctedQuery: string,
    categories: string[],
    removedConditionIds: string[],
  ) {
    if (!draft) return;
    const conditions = draft.conditions.filter((cond) => !removedConditionIds.includes(cond.id));
    setBuildingGraph(true);
    setAiError("");
    try {
      await onConfirmAndBuild({
        originalQuery: draft.originalQuery,
        confirmedQuery: correctedQuery,
        categories,
        conditions,
      });
      setDraft(null);
    } catch (error) {
      setAiError(error instanceof Error ? error.message : "Could not build the product graph.");
    } finally {
      setBuildingGraph(false);
    }
  }

  function updateTyping(value: string, selectionStart: number | null) {
    setQuery(value);
    const pos = selectionStart ?? value.length;
    const ratio = Math.min(1, Math.max(0, pos / 44));
    setCaretRatio(ratio);
    setIsTyping(true);
    if (typingTimerRef.current) window.clearTimeout(typingTimerRef.current);
    typingTimerRef.current = window.setTimeout(() => setIsTyping(false), 320);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleaned = query.trim();
    if (!cleaned) return;
    if (!authenticated) {
      onSubmitSearch(cleaned);
      return;
    }
    setSubmitted(true);
    void runHomeInterpret(cleaned);
  }

  const pointerRatio =
    pointerPos.x !== null && pointerPos.y !== null && typeof window !== "undefined"
      ? {
          x: Math.min(1, Math.max(0, pointerPos.x / Math.max(1, window.innerWidth))),
          y: Math.min(1, Math.max(0, pointerPos.y / Math.max(1, window.innerHeight))),
        }
      : null;

  const visibleLead = fullSentence.slice(0, Math.min(charCount, current.lead.length));
  const visibleAccent =
    charCount > current.lead.length
      ? fullSentence.slice(current.lead.length, charCount)
      : "";

  return (
    <div
      className="home-landing"
      onPointerMove={(e) => setPointerPos({ x: e.clientX, y: e.clientY })}
      onPointerLeave={() => setPointerPos({ x: null, y: null })}
    >
      <SpotlightParticleField pointerX={pointerPos.x} pointerY={pointerPos.y} />

      <header className="home-topbar">
        <div className="home-topbar-left">
          <button
            type="button"
            className="home-hamburger-btn"
            onClick={() => setSessionsOpen((v) => !v)}
            aria-label="Open saved sessions"
            aria-expanded={sessionsOpen}
            title="Saved sessions"
          >
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
            {authenticated && sessions.length > 0 && (
              <span className="hamburger-count">{sessions.length}</span>
            )}
          </button>

          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                <circle cx="12" cy="12" r="3" />
                <circle cx="5" cy="6" r="2" />
                <circle cx="19" cy="6" r="2" />
                <circle cx="18" cy="18" r="2" />
                <path d="M7 7.5L9.8 10M17 7.5L14.2 10M16.4 16.4L14 14" />
              </svg>
            </span>
            <span>AFOFA</span>
          </div>
        </div>

        <div className="home-topbar-right">
          <span className={`api-status api-status-${apiHealth}`}>
            <span className="status-dot" />
            {apiHealth === "online" ? "API connected" : apiHealth === "checking" ? "Connecting" : "Preview"}
          </span>
          {authenticated ? (
            <button
              className={`workspace-chip ${workspaceMode === "temporary" ? "workspace-chip-temp" : ""}`}
              type="button"
              onClick={onOpenAccount}
              aria-label="Open profile"
            >
              <span className="avatar-dot">
                {workspaceMode === "temporary" ? "G" : getInitials(profile.name)}
              </span>
              <span>
                {workspaceMode === "temporary"
                  ? `Guest · ${tempMinutesLeft ?? 30}m`
                  : profile.name}
              </span>
            </button>
          ) : (
            <button
              type="button"
              className="home-signin-btn"
              onClick={onOpenLogin}
            >
              Sign in
            </button>
          )}
        </div>
      </header>

      {sessionsOpen && (
        <div
          className="home-drawer-backdrop"
          onClick={() => setSessionsOpen(false)}
        >
          <aside
            className="home-sessions-drawer"
            aria-label="Saved search sessions"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="home-sessions-head">
              <div>
                <span className="panel-label">
                  {workspaceMode === "temporary" ? "DEMO SESSIONS" : "MY SESSIONS"}
                </span>
                <h2>Saved Graphs, Chats &amp; Notes</h2>
              </div>
              <div className="home-drawer-head-right">
                <span className="home-sessions-count">{sessions.length}</span>
                <button
                  type="button"
                  className="detail-close-btn"
                  onClick={() => setSessionsOpen(false)}
                  aria-label="Close sessions menu"
                  title="Close"
                >
                  ×
                </button>
              </div>
            </div>

            <div className="home-sessions-list">
              {deleteError && <p role="alert">{deleteError}</p>}
              {!authenticated ? (
                <div className="home-sessions-empty">
                  <p>Sign in to view your saved search sessions, graphs, ALi chats, and notes.</p>
                  <button
                    type="button"
                    className="primary-button"
                    onClick={() => {
                      setSessionsOpen(false);
                      onOpenLogin();
                    }}
                  >
                    Sign in →
                  </button>
                </div>
              ) : sessions.length > 0 ? (
                sessions.map((session) => {
                  const isCurrent = session.id === activeSessionId;
                  const userTurns =
                    session.chatMessages?.filter((m) => m.role === "user") ?? [];
                  const lastQuestion = userTurns[userTurns.length - 1]?.text;
                  const chatCount = userTurns.length || session.qaCount;
                  const noteCount = session.notes?.length ?? 0;

                  return (
                    <div key={session.id} className="home-session-entry">
                    <button
                      type="button"
                      className={`home-session-card ${isCurrent ? "home-session-card-active" : ""}`}
                      onClick={() => {
                        setSessionsOpen(false);
                        onSelectSession(session);
                      }}
                    >
                      <div className="home-session-top">
                        <strong>{session.title}</strong>
                        <span className="home-session-cache">{session.cacheDaysRemaining}d</span>
                      </div>

                      <p className="home-session-query">{session.confirmedQuery}</p>

                      <div className="home-session-graphs">
                        {session.categories.map((cat) => (
                          <span key={cat} className="home-session-cat-pill">
                            {cat}
                          </span>
                        ))}
                      </div>

                      <div className="home-session-chat-row">
                        <span className="home-session-chat-badge">
                          💬 {chatCount} · 📝 {noteCount}
                        </span>
                        <span className="home-session-chat-preview">
                          {lastQuestion ?? "No questions yet"}
                        </span>
                      </div>

                      <div className="home-session-foot">
                        <span>{session.createdAt}</span>
                        <span className="home-session-open">Open workspace →</span>
                      </div>
                    </button>
                    <button type="button" className="home-session-delete"
                      aria-label={`Delete session ${session.title}`} disabled={!!deleting}
                      onClick={() => void removeSession(session)}>
                      {deleting === session.id ? "Deleting…" : "Delete"}
                    </button>
                    </div>
                  );
                })
              ) : (
                <div className="home-sessions-empty">
                  <p>No saved sessions in this workspace yet. Search below to create one.</p>
                </div>
              )}
            </div>

            <button
              type="button"
              className="home-new-session-btn"
              disabled={aiBusy || buildingGraph}
              onClick={() => {
                setSessionsOpen(false);
                setDraft(null);
                setAiError("");
                setQuery("");
                requestAnimationFrame(() => searchInputRef.current?.focus());
              }}
            >
              + New session
            </button>
          </aside>
        </div>
      )}

      <div className="home-stage">
        <FlyingProductPosters
          zone="top"
          pointerRatio={pointerRatio}
          onPickPoster={(posterQuery) => {
            setQuery(posterQuery);
            if (!authenticated) {
              onSubmitSearch(posterQuery);
              return;
            }
            setSubmitted(true);
            void runHomeInterpret(posterQuery);
          }}
        />

        <main className="home-center">
          <div className="dynamic-copy-box" aria-live="polite">
            <p className="dynamic-para">
              <span className="dynamic-lead">{visibleLead}</span>
              <span className="dynamic-accent">{visibleAccent}</span>
              <span className="typing-caret" aria-hidden="true" />
            </p>
          </div>

          <form
            className={`single-search-bar ${isFocused ? "single-search-bar-focused" : ""}`}
            onSubmit={handleSubmit}
            role="search"
          >
            <span className="search-glass" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="11" cy="11" r="8" />
                <path d="m21 21-4.3-4.3" />
              </svg>
            </span>
            <label className="sr-only" htmlFor="home-single-search">
              Describe the software you are looking for
            </label>
            <input
              ref={searchInputRef}
              id="home-single-search"
              type="text"
              value={query}
              placeholder="I need a note-taking app that stores data in a database…"
              onFocus={() => setIsFocused(true)}
              onBlur={() => setIsFocused(false)}
              onChange={(e) => updateTyping(e.target.value, e.target.selectionStart)}
              onKeyUp={(e) =>
                setCaretRatio(
                  Math.min(1, Math.max(0, (e.currentTarget.selectionStart ?? query.length) / 44)),
                )
              }
              autoComplete="off"
            />
            <button
              type="submit"
              className="single-search-submit"
              disabled={!query.trim() || aiBusy || buildingGraph}
              aria-label="Find matching software"
              title="Find matching software"
            >
              <svg className="cta-icon" width="21" height="21" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M6.5 3.5L7.6 6.4L10.5 7.5L7.6 8.6L6.5 11.5L5.4 8.6L2.5 7.5L5.4 6.4L6.5 3.5Z"
                  fill="#FDE68A"
                />
                <path
                  d="M7 17L19 5M19 5H11M19 5V13"
                  stroke="currentColor"
                  strokeWidth="2.3"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
          </form>

          {aiBusy && (
            <p className="query-hint home-ai-status" role="status">
              Interpreting your software need…
            </p>
          )}
          {aiError && (
            <p className="error-message home-ai-error" role="alert">
              {aiError}
            </p>
          )}

          {draft ? (
            <div className="home-confirm-wrap">
              <InterpretationConfirmCard
                key={draft.originalQuery + draft.correctedQuery}
                draft={draft}
                busy={buildingGraph}
                onConfirm={(correctedQuery, categories, removedConditionIds) =>
                  void handleConfirmDraft(correctedQuery, categories, removedConditionIds)
                }
                onDismiss={() => setDraft(null)}
              />
            </div>
          ) : (
            <NotebookScribe
              isFocused={isFocused}
              isTyping={isTyping}
              typingProgress={caretRatio}
              submitted={submitted}
              queryLength={query.length}
              pointerRatio={pointerRatio}
            />
          )}
        </main>

        <FlyingProductPosters
          zone="bottom"
          pointerRatio={pointerRatio}
          onPickPoster={(posterQuery) => {
            setQuery(posterQuery);
            if (!authenticated) {
              onSubmitSearch(posterQuery);
              return;
            }
            setSubmitted(true);
            void runHomeInterpret(posterQuery);
          }}
        />
      </div>
    </div>
  );
}
