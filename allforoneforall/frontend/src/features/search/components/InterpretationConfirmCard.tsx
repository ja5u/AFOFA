import { useState } from "react";
import type { ParsedQueryDraft } from "../../../shared/types/product";

type InterpretationConfirmCardProps = {
  draft: ParsedQueryDraft;
  busy?: boolean;
  onConfirm: (correctedQuery: string, categories: string[], removedConditionIds: string[]) => void;
  onDismiss: () => void;
};

/** Step 2 confirmation card where users review refined wording, categories, and conditions before building the graph. */
export function InterpretationConfirmCard({
  draft,
  busy = false,
  onConfirm,
  onDismiss,
}: InterpretationConfirmCardProps) {
  const [editedText, setEditedText] = useState("");
  const [removedConditionIds, setRemovedConditionIds] = useState<string[]>([]);

  const activeCorrected = editedText || draft.correctedQuery;
  const activeCount = Math.max(0, draft.conditions.length - removedConditionIds.length);

  function toggleCondition(id: string) {
    setRemovedConditionIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  }

  return (
    <div className="confirmation-card" role="region" aria-label="Confirm interpreted search">
      <div className="confirmation-head">
        <div>
          <span className="panel-label ai-label">✦ STEP 2 · CONFIRM AI INTERPRETATION</span>
          <p className="confirmation-subtitle">
            Review the refined wording, matched categories, and checkable catalog conditions before building the graph.
          </p>
        </div>
        <button type="button" className="text-button" onClick={onDismiss} disabled={busy}>
          Dismiss
        </button>
      </div>

      <label className="confirmation-input-wrap">
        <span className="sr-only">Refined search wording</span>
        <input
          type="text"
          value={activeCorrected}
          onChange={(e) => setEditedText(e.target.value)}
          disabled={busy}
        />
      </label>

      <div className="confirmation-meta">
        <div className="meta-group">
          <span className="meta-label">Matched categories ({draft.categories.length}):</span>
          <div className="chip-row">
            {draft.categories.length > 0 ? (
              draft.categories.map((cat) => (
                <span key={cat} className="category-badge">{cat}</span>
              ))
            ) : (
              <span className="muted-inline">No matching category found — refine wording above and try again.</span>
            )}
          </div>
        </div>

        <div className="meta-group">
          <span className="meta-label">
            Checkable conditions ({activeCount} active):
          </span>
          <div className="chip-row">
            {draft.conditions.length === 0 ? (
              <span className="muted-inline">None specified — results will rank by category relevance and features.</span>
            ) : (
              draft.conditions.map((cond) => {
                const active = !removedConditionIds.includes(cond.id);
                return (
                  <button
                    key={cond.id}
                    type="button"
                    className={`condition-chip ${active ? "condition-chip-active" : "condition-chip-off"}`}
                    onClick={() => toggleCondition(cond.id)}
                    disabled={busy}
                  >
                    <span>{cond.label}</span>
                    <span aria-hidden="true">{active ? "×" : "+"}</span>
                  </button>
                );
              })
            )}
          </div>
        </div>
      </div>

      <div className="confirmation-actions">
        <span className="query-hint">
          Ranking: all {activeCount} conditions first, then closest partial matches.
        </span>
        <button
          type="button"
          className="primary-button"
          disabled={busy || !draft.categories.length || !activeCorrected.trim()}
          onClick={() => onConfirm(activeCorrected, draft.categories, removedConditionIds)}
        >
          {busy ? "Building graph…" : <>Confirm &amp; build product graph <span aria-hidden="true">→</span></>}
        </button>
      </div>
    </div>
  );
}
