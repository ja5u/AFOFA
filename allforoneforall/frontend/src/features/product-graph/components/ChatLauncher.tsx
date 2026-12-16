export function ChatLauncher({ onOpen, isAsking }: { onOpen: () => void; isAsking?: boolean }) {
  return (
    <button
      type="button"
      className="graph-chat-launcher"
      onClick={onOpen}
      aria-label="Open ALi Chatbot"
    >
      <span className="graph-chat-launcher-icon" aria-hidden="true">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </svg>
      </span>
      <span>Ask ALi</span>
      {isAsking && <span className="graph-chat-launcher-badge">Thinking…</span>}
    </button>
  );
}

