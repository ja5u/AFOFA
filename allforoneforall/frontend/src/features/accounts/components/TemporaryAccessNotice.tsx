type TemporaryAccessNoticeProps = {
  minutesLeft: number | null;
  onSwitchToPersonal: () => void;
};

export function TemporaryAccessNotice({
  minutesLeft,
  onSwitchToPersonal,
}: TemporaryAccessNoticeProps) {
  if (minutesLeft === null) return null;
  return (
    <div className="temporary-access-banner" role="status">
      <div>
        <strong>Shared 30-minute temporary workspace</strong>
        <span>
          {" "}· Expires in {minutesLeft} min. Queries here are visible to other temporary-password visitors.
        </span>
      </div>
      <button type="button" className="text-button" onClick={onSwitchToPersonal}>
        Sign out to switch accounts
      </button>
    </div>
  );
}
