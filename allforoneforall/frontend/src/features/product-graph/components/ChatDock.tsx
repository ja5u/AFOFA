import { lazy, Suspense, useState } from "react";
import type { GraphChatbotProps } from "./GraphChatbot";
import { ChatLauncher } from "./ChatLauncher";

const GraphChatbot = lazy(() => import("./GraphChatbot").then(m => ({ default: m.GraphChatbot })));

export function ChatDock(props: GraphChatbotProps) {
  // Keep chat mounted after first use so collapsing it preserves drafts and pending answers.
  const [started, setStarted] = useState(props.defaultOpen ?? false);
  const dock = `graph-chatbot-dock ${props.offsetForDrawer ? "graph-chatbot-dock-shifted" : ""}`;
  if (!started) {
    return <div className={dock}><ChatLauncher onOpen={() => setStarted(true)} /></div>;
  }
  return (
    <Suspense fallback={<div className={dock} role="status">Opening chat…</div>}>
      <GraphChatbot {...props} defaultOpen />
    </Suspense>
  );
}

