import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import type { SessionNote } from "../../../shared/types/product";

type SessionNotesViewProps = {
  activeCategory: string;
  notes: SessionNote[];
  onAddNotes: (newNotes: SessionNote[]) => void;
  onUpdateNote: (noteId: string, patch: Partial<SessionNote>) => void;
  onDeleteNote: (noteId: string) => void;
  onOpenProductInGraph: (productId: string) => void;
};

function parseImportedContent(
  rawText: string,
  fileName: string,
): Omit<SessionNote, "id" | "createdAt">[] {
  const trimmed = rawText.trim();
  if (!trimmed) return [];

  if (fileName.toLowerCase().endsWith(".json")) {
    try {
      const parsed = JSON.parse(trimmed) as unknown;
      const list = Array.isArray(parsed) ? parsed : [parsed];
      const extracted: Omit<SessionNote, "id" | "createdAt">[] = [];
      for (const item of list) {
        if (typeof item === "string" && item.trim()) {
          extracted.push({
            title: fileName.replace(/\.[^.]+$/, ""),
            content: item.trim(),
            source: "imported",
          });
        } else if (item && typeof item === "object") {
          const rec = item as Record<string, unknown>;
          const body = String(rec.content ?? rec.text ?? rec.body ?? rec.note ?? "").trim();
          if (!body) continue;
          const title = String(rec.title ?? rec.heading ?? fileName.replace(/\.[^.]+$/, "")).trim();
          extracted.push({
            title: title || "Imported note",
            content: body,
            source: "imported",
            productName: typeof rec.productName === "string" ? rec.productName : undefined,
          });
        }
      }
      if (extracted.length > 0) return extracted;
    } catch {
      // Fall back to plain-text import when JSON parsing fails.
    }
  }

  const headingMatches = [...trimmed.matchAll(/^#{1,3}\s+(.+)$/gm)];
  if (headingMatches.length >= 2) {
    const sections: Omit<SessionNote, "id" | "createdAt">[] = [];
    for (let i = 0; i < headingMatches.length; i++) {
      const match = headingMatches[i];
      const title = match[1].trim();
      const start = (match.index ?? 0) + match[0].length;
      const end = i + 1 < headingMatches.length ? headingMatches[i + 1].index : trimmed.length;
      const body = trimmed.slice(start, end).trim();
      if (body) {
        sections.push({ title, content: body, source: "imported" });
      }
    }
    if (sections.length > 0) return sections;
  }

  const firstHeading = headingMatches[0]?.[1]?.trim();
  const content = firstHeading
    ? trimmed.replace(/^#{1,3}\s+.+\r?\n?/, "").trim() || trimmed
    : trimmed;

  return [
    {
      title: firstHeading || fileName.replace(/\.[^.]+$/, "") || "Imported note",
      content,
      source: "imported",
    },
  ];
}

export function SessionNotesView({
  activeCategory,
  notes,
  onAddNotes,
  onUpdateNote,
  onDeleteNote,
  onOpenProductInGraph,
}: SessionNotesViewProps) {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [pasteMode, setPasteMode] = useState(false);
  const [pasteText, setPasteText] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  function showStatus(msg: string) {
    setFeedback(msg);
    window.setTimeout(() => setFeedback((prev) => (prev === msg ? null : prev)), 3200);
  }

  function handleSaveManual(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = content.trim();
    if (!body) return;

    const note: SessionNote = {
      id: `note-${Date.now()}`,
      title: title.trim() || `${activeCategory} note`,
      content: body,
      source: "manual",
      createdAt: "Just now",
    };

    onAddNotes([note]);
    setTitle("");
    setContent("");
    showStatus("Manual note saved.");
  }

  async function handleFileImport(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    const text = await file.text();
    const parsed = parseImportedContent(text, file.name);
    if (!parsed.length) {
      showStatus(`No readable note content found in ${file.name}.`);
      return;
    }

    const stamped: SessionNote[] = parsed.map((item, idx) => ({
      ...item,
      id: `imp-${Date.now()}-${idx}`,
      createdAt: `Imported · ${file.name}`,
    }));
    onAddNotes(stamped);
    showStatus(`Imported ${stamped.length} note${stamped.length > 1 ? "s" : ""} from ${file.name}.`);
  }

  function handlePasteImport() {
    const parsed = parseImportedContent(pasteText, "pasted-notes.md");
    if (!parsed.length) return;
    const stamped: SessionNote[] = parsed.map((item, idx) => ({
      ...item,
      id: `paste-${Date.now()}-${idx}`,
      createdAt: "Imported from text",
    }));
    onAddNotes(stamped);
    setPasteText("");
    setPasteMode(false);
    showStatus(`Imported ${stamped.length} note${stamped.length > 1 ? "s" : ""}.`);
  }

  return (
    <section className="notes-workspace" aria-label="Session notes workspace">
      <div className="panel notes-composer-card">
        <div className="notes-composer-head">
          <div>
            <span className="panel-label">WRITE OR IMPORT NOTES</span>
            <h2>Session Notes</h2>
          </div>
          <div className="notes-import-actions">
            <input
              ref={fileInputRef}
              type="file"
              accept=".md,.txt,.json,text/markdown,text/plain,application/json"
              className="sr-only"
              onChange={handleFileImport}
            />
            <button
              type="button"
              className="quiet-button"
              onClick={() => fileInputRef.current?.click()}
            >
              ↑ Import (.md / .txt / .json)
            </button>
            <button
              type="button"
              className={`quiet-button ${pasteMode ? "quiet-button-active" : ""}`}
              onClick={() => setPasteMode((v) => !v)}
            >
              Paste &amp; Import
            </button>
          </div>
        </div>

        {feedback && <div className="notes-feedback-banner">{feedback}</div>}

        {pasteMode ? (
          <div className="notes-paste-box">
            <label className="mini-heading" htmlFor="notes-paste-input">
              Paste Markdown or plain text (headings become separate notes)
            </label>
            <textarea
              id="notes-paste-input"
              rows={5}
              value={pasteText}
              onChange={(e) => setPasteText(e.target.value)}
              placeholder={"## Summary\nKey takeaways...\n\n## Next steps\nFollow up on pricing"}
            />
            <div className="notes-form-foot">
              <button type="button" className="text-button" onClick={() => setPasteMode(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="primary-button"
                disabled={!pasteText.trim()}
                onClick={handlePasteImport}
              >
                Import Pasted Notes
              </button>
            </div>
          </div>
        ) : (
          <form className="notes-manual-form" onSubmit={handleSaveManual}>
            <input
              type="text"
              className="notes-title-input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Note title (optional)"
              aria-label="Note title"
            />

            <textarea
              rows={4}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Write your manual note here, or click '+ Save to Notes' on any reply from ALi…"
              aria-label="Note content"
            />

            <div className="notes-form-foot">
              <span className="muted-inline">
                Saved inside this session alongside your graphs &amp; chat thread.
              </span>
              <button type="submit" className="primary-button" disabled={!content.trim()}>
                + Save Note
              </button>
            </div>
          </form>
        )}
      </div>

      {notes.length > 0 && (
        <div className="notes-list-grid">
          {notes.map((note) => {
            const isEditing = editingId === note.id;
            return (
              <article key={note.id} className="note-card">
                <div className="note-card-top">
                  <div className="note-card-badges">
                    <span className={`note-source-badge note-source-${note.source}`}>
                      {note.source === "chat"
                        ? "From Chat"
                        : note.source === "imported"
                          ? "Imported"
                          : "Manual"}
                    </span>
                    {note.productName && (
                      <button
                        type="button"
                        className="note-product-chip"
                        onClick={() => note.productId && onOpenProductInGraph(note.productId)}
                        title="Open in Graph View"
                      >
                        {note.productName} →
                      </button>
                    )}
                  </div>

                  <div className="note-card-controls">
                    {!isEditing && (
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => {
                          setEditingId(note.id);
                          setEditTitle(note.title);
                          setEditContent(note.content);
                        }}
                      >
                        Edit
                      </button>
                    )}
                    <button
                      type="button"
                      className="detail-close-btn"
                      aria-label={`Delete ${note.title}`}
                      title="Delete note"
                      onClick={() => onDeleteNote(note.id)}
                    >
                      ×
                    </button>
                  </div>
                </div>

                {isEditing ? (
                  <div className="note-edit-stack">
                    <input
                      type="text"
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                    />
                    <textarea
                      rows={4}
                      value={editContent}
                      onChange={(e) => setEditContent(e.target.value)}
                    />
                    <div className="notes-form-foot">
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => setEditingId(null)}
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        className="primary-button"
                        onClick={() => {
                          onUpdateNote(note.id, {
                            title: editTitle.trim() || note.title,
                            content: editContent.trim() || note.content,
                          });
                          setEditingId(null);
                        }}
                      >
                        Save Changes
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <h3>{note.title}</h3>
                    <p className="note-card-body">{note.content}</p>
                    <span className="note-card-time">{note.createdAt}</span>
                  </>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
