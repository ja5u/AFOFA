import { useState, type FormEvent } from "react";
import type { UserProfile } from "../../../shared/types/product";

type AccountModalProps = {
  open: boolean;
  profile: UserProfile;
  workspaceMode: "personal" | "temporary";
  tempMinutesLeft: number | null;
  stats: {
    sessions: number;
    chats: number;
    notes: number;
  };
  onClose: () => void;
  onSaveProfile: (next: UserProfile) => Promise<void>;
  onSignOut: () => void;
};

export function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function AccountModal({
  open,
  profile,
  workspaceMode,
  tempMinutesLeft,
  stats,
  onClose,
  onSaveProfile,
  onSignOut,
}: AccountModalProps) {
  const isGuest = workspaceMode === "temporary";
  const [name, setName] = useState(isGuest ? "Guest User" : profile.name);
  const email = profile.email;
  const [role, setRole] = useState(isGuest ? "Guest Preview" : profile.role);
  const [teamSize, setTeamSize] = useState(isGuest ? "Solo / Freelancer" : profile.teamSize);
  const [focusPreference, setFocusPreference] = useState(
    isGuest ? "Read-only guest session" : profile.focusPreference,
  );
  const [savedNotice, setSavedNotice] = useState(false);

  if (!open) return null;

  const displayName = isGuest ? "Guest User" : name.trim() || profile.name;
  const displayEmail = isGuest ? profile.name : email.trim() || profile.email;
  const displayRole = isGuest ? "Temporary Guest Account" : role.trim() || profile.role;

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (isGuest) return;
    const cleanedName = name.trim() || profile.name;
    try { await onSaveProfile({
      name: cleanedName,
      email: email.trim() || profile.email,
      role: role.trim() || profile.role,
      teamSize,
      focusPreference: focusPreference.trim(),
    }); } catch { window.alert("Could not save your profile."); return; }
    setSavedNotice(true);
    window.setTimeout(() => setSavedNotice(false), 2400);
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="User profile"
      onClick={onClose}
    >
      <div className="modal-card profile-modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="profile-hero">
            <span className="profile-avatar-lg" aria-hidden="true">
              {isGuest ? "G" : getInitials(displayName)}
            </span>
            <div>
              <div className="profile-name-row">
                <h3>{displayName}</h3>
                <span className="profile-status-badge">
                  {isGuest
                    ? `Guest · ${tempMinutesLeft ?? 30}m`
                    : "Member"}
                </span>
              </div>
              <p className="profile-subline">
                {displayEmail} · {displayRole}
              </p>
            </div>
          </div>

          <button type="button" className="icon-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <div className="profile-stats-row">
          <div className="profile-stat-card">
            <strong>{stats.sessions}</strong>
            <span>Sessions</span>
          </div>
          <div className="profile-stat-card">
            <strong>{stats.chats}</strong>
            <span>ALi Chats</span>
          </div>
          <div className="profile-stat-card">
            <strong>{stats.notes}</strong>
            <span>Notes</span>
          </div>
        </div>

        {isGuest && (
          <div className="profile-guest-notice" role="status">
            Everyone using temporary access can see and edit this workspace.
          </div>
        )}

        {savedNotice && <div className="notes-feedback-banner">Profile updated.</div>}

        <form className="profile-form" onSubmit={handleSubmit}>
          {!isGuest && <>
          <div className="profile-form-grid">
            <label className="profile-field">
              <span>Full name</span>
              <input
                type="text"
                value={isGuest ? "Guest User" : name}
                disabled={isGuest}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
                required={!isGuest}
              />
            </label>

            <label className="profile-field">
              <span>Email</span>
              <input
                type="email"
                value={isGuest ? "guest@afofa.local" : email}
                disabled={isGuest}
                readOnly
                placeholder="you@company.com"
                required={!isGuest}
              />
            </label>

            <label className="profile-field">
              <span>Role</span>
              <input
                type="text"
                value={isGuest ? "Guest Preview" : role}
                disabled={isGuest}
                onChange={(e) => setRole(e.target.value)}
                placeholder="Product Manager, Founder…"
              />
            </label>

            <label className="profile-field">
              <span>Company size</span>
              <select
                value={isGuest ? "Solo / Freelancer" : teamSize}
                disabled={isGuest}
                onChange={(e) => setTeamSize(e.target.value)}
              >
                <option value="Solo / Freelancer">Solo / Freelancer</option>
                <option value="Small business (2–50)">Small business (2–50)</option>
                <option value="Midsize (51–250)">Midsize (51–250)</option>
                <option value="Enterprise (250+)">Enterprise (250+)</option>
              </select>
            </label>
          </div>

          <label className="profile-field">
            <span>Buying priority</span>
            <input
              type="text"
              value={isGuest ? "Disabled in guest mode" : focusPreference}
              disabled={isGuest}
              onChange={(e) => setFocusPreference(e.target.value)}
              placeholder="e.g. Free version, Slack integration, fast onboarding"
            />
          </label>

          </>}
          <div className="profile-footer-bar">
            <div className="profile-footer-links">
              <button
                type="button"
                className="text-button profile-signout-btn"
                onClick={() => {
                  onClose();
                  onSignOut();
                }}
              >
                Sign out
              </button>
            </div>

            <div className="profile-actions">
              <button type="button" className="quiet-button" onClick={onClose}>
                Close
              </button>
              {!isGuest && <button type="submit" className="primary-button">
                Save Profile
              </button>}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
