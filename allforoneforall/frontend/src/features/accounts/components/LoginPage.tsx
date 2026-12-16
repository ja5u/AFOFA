import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from "react";
import gsap from "gsap";
import type { ApiHealth } from "../../../shared/api/health";
import { StreetFlyingPapers } from "../../product-graph/components/StreetFlyingPapers";
import { SpotlightParticleField } from "../../search/components/SpotlightParticleField";

const ProductContainerShipCanvas = lazy(() => import("./ProductContainerShipCanvas").then(m => ({ default: m.ProductContainerShipCanvas })));

type LoginPageProps = {
  apiHealth: ApiHealth["state"];
  defaultEmail: string;
  pendingQuery?: string | null;
  onBackHome: () => void;
  onLogin: (payload: { name?: string; email: string; password: string }) => Promise<void>;
  onContinueAsGuest: () => Promise<void>;
};

export function LoginPage({
  apiHealth,
  defaultEmail,
  pendingQuery,
  onBackHome,
  onLogin,
  onContinueAsGuest,
}: LoginPageProps) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState(defaultEmail);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pointerPos, setPointerPos] = useState<{ x: number | null; y: number | null }>({
    x: null,
    y: null,
  });
  const cardRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!cardRef.current) return;
    const ctx = gsap.context(() => {
      gsap.from(cardRef.current, {
        x: 34,
        opacity: 0,
        duration: 0.75,
        ease: "power3.out",
      });
    });
    return () => ctx.revert();
  }, []);

  const [busy, setBusy] = useState(false);
  async function submit(action: () => Promise<void>) {
    if (busy) return;
    setError(null);
    setBusy(true);
    try { await action(); }
    catch (err) { setError(err instanceof Error ? err.message : "Please try again."); }
    finally { setBusy(false); }
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmedEmail = email.trim();
    if (!trimmedEmail || (mode === "signup" && !trimmedEmail.includes("@"))) {
      setError(mode === "signup" ? "Enter a valid email address." : "Enter your email or temporary username.");
      return;
    }
    if (mode === "signup" && name.trim().length < 2) {
      setError("Please enter your full name.");
      return;
    }
    if (!password || (mode === "signup" && password.length < 8)) {
      setError(mode === "signup" ? "Use at least 8 characters." : "Enter your password.");
      return;
    }

    setError(null);
    void submit(() => onLogin({
      password,
      name: mode === "signup" ? name.trim() : undefined,
      email: trimmedEmail,
    }));
  }

  return (
    <div
      className="auth-page"
      onPointerMove={(e) => setPointerPos({ x: e.clientX, y: e.clientY })}
      onPointerLeave={() => setPointerPos({ x: null, y: null })}
    >
      <SpotlightParticleField pointerX={pointerPos.x} pointerY={pointerPos.y} />
      <StreetFlyingPapers />

      <header className="auth-topbar">
        <button
          type="button"
          className="brand brand-button"
          onClick={onBackHome}
          aria-label="Back to AFOFA home"
        >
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
        </button>

        <span className={`api-status api-status-${apiHealth}`}>
          <span className="status-dot" />
          {apiHealth === "online" ? "API connected" : apiHealth === "checking" ? "Connecting" : "Preview mode"}
        </span>
      </header>

      <main className="auth-stage auth-split-stage">
        <div className="auth-ship-col">
          <Suspense fallback={null}><ProductContainerShipCanvas /></Suspense>
        </div>

        <section
          ref={cardRef}
          className="auth-card"
          aria-label="Sign in or create account"
        >
          {pendingQuery && (
            <div className="auth-pending-banner" role="status">
              Sign in to search: <strong>&ldquo;{pendingQuery}&rdquo;</strong>
            </div>
          )}

          <div className="auth-header">
            <span className="panel-label">WELCOME TO AFOFA</span>
            <h1>{mode === "signin" ? "Sign in to your workspace" : "Create your account"}</h1>
            <p className="muted-copy">
              Save your category graphs, ALi chat history, comparisons, and notes across sessions.
            </p>
          </div>

          <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signin"}
              className={`auth-tab ${mode === "signin" ? "auth-tab-active" : ""}`}
              onClick={() => {
                setMode("signin");
                setError(null);
              }}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signup"}
              className={`auth-tab ${mode === "signup" ? "auth-tab-active" : ""}`}
              onClick={() => {
                setMode("signup");
                setError(null);
              }}
            >
              Create account
            </button>
          </div>

          {error && (
            <div className="auth-error" role="alert">
              {error}
            </div>
          )}

          <form className="auth-form" onSubmit={handleSubmit} noValidate>
            {mode === "signup" && (
              <label className="profile-field">
                <span>Full name</span>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Aksu"
                  autoComplete="name"
                />
              </label>
            )}

            <label className="profile-field">
              <span>{mode === "signup" ? "Email address" : "Email or temporary username"}</span>
              <input
                type={mode === "signup" ? "email" : "text"}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                autoComplete="username"
              />
            </label>

            <label className="profile-field">
              <span>Password</span>
              <div className="auth-password-wrap">
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  autoComplete={mode === "signin" ? "current-password" : "new-password"}
                />
                <button
                  type="button"
                  className="auth-eye-btn"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
            </label>

            <button type="submit" className="auth-submit-btn" disabled={busy}>
              {mode === "signin" ? "Sign In →" : "Create Account →"}
            </button>
          </form>

          <div className="auth-divider">
            <span>or</span>
          </div>

          <button
            type="button"
            className="auth-guest-btn"
            disabled={busy}
            onClick={() => void submit(onContinueAsGuest)}
          >
            Create temporary account · 30 minutes
          </button>
          <p className="muted-copy">All guests share searches, chats, notes and comparisons. Keep personal information out of this workspace.</p>
        </section>
      </main>
    </div>
  );
}
