type NotebookScribeProps = {
  isFocused: boolean;
  isTyping: boolean;
  typingProgress: number; // 0..1 across search input
  submitted: boolean;
  queryLength: number;
  pointerRatio?: { x: number; y: number } | null;
};

const NOTE_LINES = [
  { y: 40, maxLen: 46 },
  { y: 53, maxLen: 42 },
  { y: 66, maxLen: 45 },
  { y: 79, maxLen: 38 },
  { y: 92, maxLen: 34 },
];

export function NotebookScribe({
  isFocused,
  isTyping,
  typingProgress,
  submitted,
  queryLength,
  pointerRatio = null,
}: NotebookScribeProps) {
  const active = isFocused || queryLength > 0;

  // Eye pupils look upward toward search bar & sweep left-to-right with typing caret
  const pupilX = active
    ? (typingProgress - 0.5) * 6.4
    : pointerRatio
      ? (pointerRatio.x - 0.5) * 5.4
      : 0;
  const pupilY = submitted
    ? -0.8
    : active
      ? -2.8
      : pointerRatio
        ? (pointerRatio.y - 0.55) * 3.8
        : 0.4;

  const eyeStyle = {
    transform: `translate(${pupilX.toFixed(2)}px, ${pupilY.toFixed(2)}px)`,
  };

  // Reveal handwritten ink lines proportionally to characters typed (0..65 chars)
  const totalInkUnits = Math.min(1, queryLength / 65) * NOTE_LINES.length;

  let activeLineIdx = Math.min(NOTE_LINES.length - 1, Math.floor(totalInkUnits));
  let activeLineRatio = totalInkUnits - Math.floor(totalInkUnits);
  if (totalInkUnits >= NOTE_LINES.length) {
    activeLineIdx = NOTE_LINES.length - 1;
    activeLineRatio = 1;
  }

  // Pen nib rests at the exact end of the written ink on the right page
  const activeLine = NOTE_LINES[activeLineIdx];
  const nibX = 123 + activeLineRatio * activeLine.maxLen;
  const nibY = activeLine.y;

  const stageClass = [
    "notebook-stage",
    active ? "notebook-active" : "",
    isTyping ? "notebook-writing" : "notebook-paused",
    submitted ? "notebook-submitted" : "",
  ]
    .filter(Boolean)
    .join(" ");

  const statusText = submitted
    ? "Notes captured! Finding your matches…"
    : isTyping
      ? "Taking notes as you write…"
      : queryLength > 0
        ? "Notes paused — keep typing to add more."
        : isFocused
          ? "Ready with pen & notebook — start typing!"
          : "Write above — our notebook & pen will jot it down.";

  return (
    <div className={stageClass} aria-hidden="true">
      <svg viewBox="0 0 220 132" className="notebook-svg">
        <defs>
          <linearGradient id="bookCoverGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#0F2C59" />
            <stop offset="100%" stopColor="#1E40AF" />
          </linearGradient>
          <linearGradient id="leftPageGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="88%" stopColor="#F8FAFC" />
            <stop offset="100%" stopColor="#E2E8F0" />
          </linearGradient>
          <linearGradient id="rightPageGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#E2E8F0" />
            <stop offset="12%" stopColor="#F8FAFC" />
            <stop offset="100%" stopColor="#FFFFFF" />
          </linearGradient>
          <linearGradient id="penBarrelGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#3B82F6" />
            <stop offset="55%" stopColor="#2563EB" />
            <stop offset="100%" stopColor="#4F46E5" />
          </linearGradient>
        </defs>

        {/* Soft floor shadow */}
        <ellipse cx="106" cy="121" rx="74" ry="6" fill="#CBD5E1" opacity="0.55" />

        {/* Amber bookmark ribbon peeking from bottom */}
        <path d="M98 110 L98 126 L104 121 L110 126 L110 110 Z" fill="#F59E0B" />

        {/* Hardcover book base */}
        <rect x="26" y="20" width="160" height="94" rx="10" fill="url(#bookCoverGrad)" />
        {/* Spine ridge */}
        <rect x="102" y="18" width="8" height="98" rx="3" fill="#042B52" />

        {/* Left Page (Eyes + Expression) */}
        <path
          d="M32 25 L103 25 C105 25, 106 26, 106 28 L106 108 C96 105, 42 105, 32 108 Z"
          fill="url(#leftPageGrad)"
          stroke="#CBD5E1"
          strokeWidth="1"
        />

        {/* Right Page (Ruled lines + Live Notes) */}
        <path
          d="M106 28 C106 26, 107 25, 109 25 L180 25 L180 108 C170 105, 116 105, 106 108 Z"
          fill="url(#rightPageGrad)"
          stroke="#CBD5E1"
          strokeWidth="1"
        />

        {/* Left Page: Friendly Book Eyes & Smile */}
        <rect x="46" y="34" width="32" height="3" rx="1.5" fill="#CBD5E1" />
        <ellipse cx="47" cy="74" rx="4.5" ry="2.6" fill="#FDA4AF" opacity="0.7" />
        <ellipse cx="91" cy="74" rx="4.5" ry="2.6" fill="#FDA4AF" opacity="0.7" />

        <g className="book-eyes-blink">
          <circle cx="56" cy="60" r="10.5" fill="#FFFFFF" stroke="#94A3B8" strokeWidth="1.4" />
          <circle cx="82" cy="60" r="10.5" fill="#FFFFFF" stroke="#94A3B8" strokeWidth="1.4" />
          <circle cx="56" cy="60" r="5.2" fill="#0F172A" style={eyeStyle} className="book-pupil" />
          <circle cx="82" cy="60" r="5.2" fill="#0F172A" style={eyeStyle} className="book-pupil" />
          <circle cx="57.8" cy="58.2" r="1.8" fill="#FFFFFF" style={eyeStyle} className="book-pupil" />
          <circle cx="83.8" cy="58.2" r="1.8" fill="#FFFFFF" style={eyeStyle} className="book-pupil" />
        </g>

        <path d="M63 78 Q69 83 75 78" stroke="#1E3A8A" strokeWidth="2.2" fill="none" strokeLinecap="round" />

        {/* Right Page: Ruled Paper Guides & Written Ink Notes */}
        <rect x="120" y="29" width="24" height="3" rx="1.5" fill="#93C5FD" />
        {NOTE_LINES.map((line, i) => {
          const lineFill = Math.max(0, Math.min(1, totalInkUnits - i));
          const inkWidth = lineFill * line.maxLen;
          return (
            <g key={line.y}>
              <line
                x1="120"
                y1={line.y + 3}
                x2={120 + line.maxLen + 4}
                y2={line.y + 3}
                stroke="#E2E8F0"
                strokeWidth="1.2"
                strokeLinecap="round"
              />
              {inkWidth > 0.5 && (
                <path
                  d={`M 120 ${line.y} Q ${120 + inkWidth * 0.25} ${line.y - 2.2}, ${120 + inkWidth * 0.5} ${line.y} T ${120 + inkWidth} ${line.y}`}
                  stroke="#2563EB"
                  strokeWidth="2.2"
                  fill="none"
                  strokeLinecap="round"
                />
              )}
            </g>
          );
        })}

        {submitted && (
          <path
            d="M156 96 L161 101 L171 89"
            stroke="#10B981"
            strokeWidth="2.8"
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}

        {/* Animated Pen positioned at active writing point (stops immediately when isTyping === false) */}
        <g
          className="scribe-pen-anchor"
          style={{
            transform: `translate(${nibX.toFixed(1)}px, ${nibY.toFixed(1)}px)`,
          }}
        >
          <g className="scribe-pen-motion">
            <g transform="rotate(32)">
              {/* Gold Nib tip at (0, 0) */}
              <path d="M0 0 L-4 -10 L4 -10 Z" fill="#F59E0B" stroke="#B45309" strokeWidth="0.7" />
              <circle cx="0" cy="-6" r="0.9" fill="#0F172A" />
              {/* Grip collar */}
              <rect x="-4.5" y="-17" width="9" height="7" rx="1.5" fill="#0F172A" />
              {/* Sleek cobalt-indigo pen barrel */}
              <rect x="-5" y="-56" width="10" height="39" rx="3.5" fill="url(#penBarrelGrad)" />
              {/* Metallic clip */}
              <rect x="4" y="-50" width="2.2" height="16" rx="1" fill="#FBBF24" />
              {/* Clicker / cap top */}
              <rect x="-4" y="-61" width="8" height="6" rx="2.5" fill="#1E293B" />
            </g>
          </g>
        </g>
      </svg>

      <p className="notebook-caption">{statusText}</p>
    </div>
  );
}
