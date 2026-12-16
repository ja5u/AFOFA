import { getInitials } from "../../features/accounts/components/AccountModal";
import type { UserProfile } from "../types/product";

type AppHeaderProps = {
  apiHealth: "checking" | "online" | "offline";
  profile: UserProfile;
  workspaceMode: "personal" | "temporary";
  tempMinutesLeft: number | null;
  onOpenAccount: () => void;
  onGoHome: () => void;
};

const healthLabels = {
  checking: "Connecting",
  online: "API connected",
  offline: "Preview mode",
};

export function AppHeader({
  apiHealth,
  profile,
  workspaceMode,
  tempMinutesLeft,
  onOpenAccount,
  onGoHome,
}: AppHeaderProps) {
  return (
    <header className="topbar">
      <button
        type="button"
        className="brand brand-button"
        onClick={onGoHome}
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

      <div className="header-right">
        <span className={`api-status api-status-${apiHealth}`}>
          <span className="status-dot" />
          {healthLabels[apiHealth]}
        </span>

        <button
          className={`workspace-chip ${workspaceMode === "temporary" ? "workspace-chip-temp" : ""}`}
          type="button"
          onClick={onOpenAccount}
          aria-label="Open profile"
        >
          <span className="avatar-dot">
            {workspaceMode === "temporary" ? "G" : getInitials(profile.name)}
          </span>
          <span className="workspace-chip-text">
            {workspaceMode === "temporary"
              ? `Guest · ${tempMinutesLeft ?? 30}m`
              : profile.name}
          </span>
        </button>
      </div>
    </header>
  );
}
