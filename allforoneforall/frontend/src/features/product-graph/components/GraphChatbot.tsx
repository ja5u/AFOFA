import { useEffect, useRef, useState, type FormEvent } from "react";
import type { GraphChatMessage, ProductRecord } from "../../../shared/types/product";
import { askSessionProducts } from "../../../shared/api/assistant";

import { ChatLauncher } from "./ChatLauncher";

export type GraphChatbotProps = {
  activeCategory: string;
  sessionId: string;
  products: ProductRecord[];
  sessionProducts?: ProductRecord[];
  allCatalogProducts: ProductRecord[];
  chatMessages?: GraphChatMessage[];
  defaultOpen?: boolean;
  savedNoteSourceIds?: string[];
  onSaveMessageAsNote?: (msg: GraphChatMessage, userPrompt?: string) => void;
  onChatMessagesChange?: (messages: GraphChatMessage[]) => void;
  onFocusProduct: (productId: string) => void;
  offsetForDrawer?: boolean;
};

export function GraphChatbot({
  activeCategory,
  sessionId,
  products,
  sessionProducts,
  allCatalogProducts,
  chatMessages,
  defaultOpen = false,
  savedNoteSourceIds = [],
  onSaveMessageAsNote,
  onChatMessagesChange,
  onFocusProduct,
  offsetForDrawer = false,
}: GraphChatbotProps) {
  const [open, setOpen] = useState(defaultOpen);
  const [scopeMode, setScopeMode] = useState<"category" | "all">(() =>
    sessionProducts && sessionProducts.length > products.length ? "all" : "category",
  );
  const [input, setInput] = useState("");
  const [isAsking, setIsAsking] = useState(false);
  const [localMessages, setLocalMessages] = useState<GraphChatMessage[]>(() =>
    chatMessages && chatMessages.length > 0 ? chatMessages : [],
  );

  const hasMultiCategory = Boolean(sessionProducts && sessionProducts.length > products.length);
  const activePool =
    scopeMode === "all" && sessionProducts && sessionProducts.length > 0
      ? sessionProducts
      : products;

  const welcomeMessage: GraphChatMessage = {
    id: "welcome",
    role: "assistant",
    text: "Hi, I’m ALi! How can I help you?",
  };
  const history = chatMessages ?? localMessages;
  const storedMessages = history
    .filter(msg => msg.id !== "welcome")
    .map(msg => msg.role === "assistant"
      ? { ...msg, text: msg.text.replace(/^Your current selection contains (\d+ products?\.)$/i, "$1") }
      : msg);
  const messages = [welcomeMessage, ...storedMessages];
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  useEffect(() => {
    if (open && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, open, isAsking]);

  async function askQuestion(question: string) {
    const clean = question.trim();
    if (!clean || isAsking) return;

    const userMsg: GraphChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: clean,
    };

    const withUser = [...storedMessages, userMsg];
    setLocalMessages(withUser);
    onChatMessagesChange?.(withUser);
    setIsAsking(true);
    try {
      const reply = await askSessionProducts(
        sessionId,
        clean,
        activePool.map((product) => product.identity.product_id),
      );
      const botMsg: GraphChatMessage = {
        id: reply.id,
        role: "assistant",
        text: reply.answer,
        groundedFields: reply.grounded_fields,
        matchedProductIds: reply.matched_product_ids,
      };
      const next = [...withUser, botMsg];
      setLocalMessages(next);
      onChatMessagesChange?.(next);
    } catch (error) {
      const botMsg: GraphChatMessage = {
        id: `error-${Date.now()}`,
        role: "assistant",
        text: error instanceof Error ? error.message : "The assistant could not answer right now.",
      };
      const next = [...withUser, botMsg];
      setLocalMessages(next);
      onChatMessagesChange?.(next);
    } finally {
      setIsAsking(false);
    }
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!input.trim()) return;
    askQuestion(input);
    setInput("");
  }

  function resolveProductName(pid: string): string {
    return (
      activePool.find((p) => p.identity.product_id === pid)?.identity.name ??
      allCatalogProducts.find((p) => p.identity.product_id === pid)?.identity.name ??
      pid
    );
  }

  return (
    <div className={`graph-chatbot-dock ${offsetForDrawer ? "graph-chatbot-dock-shifted" : ""}`}>
      {open ? (
        <div className="graph-chat-window" role="dialog" aria-label="Graph AI chatbot">
          <div className="graph-chat-header">
            <div className="graph-chat-title">
              <span className="graph-chat-dot" aria-hidden="true" />
              <div>
                <strong>ALi</strong>
              </div>
            </div>

            <div className="graph-chat-header-controls">
              {hasMultiCategory && (
                <button
                  type="button"
                  className="graph-chat-scope-btn"
                  onClick={() =>
                    setScopeMode((m) => (m === "all" ? "category" : "all"))
                  }
                  title="Switch between active category and all categories in session"
                >
                  {scopeMode === "all" ? "All categories" : activeCategory}
                </button>
              )}
              <button
                type="button"
                className="graph-chat-close"
                onClick={() => setOpen(false)}
                aria-label="Close graph chatbot"
                title="Close chat"
              >
                ×
              </button>
            </div>
          </div>

          <div className="graph-chat-messages" ref={scrollRef} aria-live="polite">
            {messages.map((msg, idx) => {
              const prevUser =
                idx > 0 && messages[idx - 1]?.role === "user"
                  ? messages[idx - 1].text
                  : undefined;
              const isSaved = savedNoteSourceIds.includes(msg.id);

              return (
                <div
                  key={msg.id}
                  className={`graph-chat-bubble graph-chat-bubble-${msg.role}`}
                >
                  <p>{msg.text}</p>

                  {msg.role === "assistant" && Boolean(msg.groundedFields?.length) &&
                    !/^\d+(?: of \d+)? (?:products?|tools?)(?: match)?\.?$/i.test(msg.text.trim()) &&
                    msg.matchedProductIds && msg.matchedProductIds.length > 0 && (
                    <div className="graph-chat-links">
                      {msg.matchedProductIds.map((pid) => (
                        <button
                          key={pid}
                          type="button"
                          className="graph-chat-product-pill"
                          onClick={() => onFocusProduct(pid)}
                          title="Inspect product in graph"
                        >
                          {resolveProductName(pid)} →
                        </button>
                      ))}
                    </div>
                  )}

                  {msg.role === "assistant" && idx > 0 && onSaveMessageAsNote && (
                    <div className="graph-chat-bubble-actions">
                      <button
                        type="button"
                        className={`graph-chat-save-note ${isSaved ? "graph-chat-save-note-done" : ""}`}
                        disabled={isSaved}
                        onClick={() => onSaveMessageAsNote(msg, prevUser)}
                      >
                        {isSaved ? "✓ Saved to Notes" : "+ Save to Notes"}
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
            {isAsking && (
              <div className="graph-chat-bubble graph-chat-bubble-assistant graph-chat-thinking" role="status">
                ALi is thinking
                <span aria-hidden="true"><i /><i /><i /></span>
              </div>
            )}
          </div>

          <form className="graph-chat-form" onSubmit={handleSubmit}>
            <input
              type="text"
              value={input}
              disabled={isAsking}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask ALi…"
              aria-label="Ask ALi"
            />
            <button
              type="submit"
              className="graph-chat-send"
              disabled={!input.trim() || isAsking}
              aria-label="Send message"
            >
              ↑
            </button>
          </form>
        </div>
      ) : (
        <ChatLauncher onOpen={() => setOpen(true)} isAsking={isAsking} />
      )}
    </div>
  );
}
