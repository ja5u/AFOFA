import { useState, type FormEvent } from "react";
import type { ParsedQueryDraft } from "../../../shared/types/product";
import { InterpretationConfirmCard } from "./InterpretationConfirmCard";

type QueryComposerProps = {
  draft: ParsedQueryDraft | null;
  confirmedQuery: string;
  disableInterpret?: boolean;
  onAnalyze: (query: string) => void;
  onConfirm: (correctedQuery: string, categories: string[], removedConditionIds: string[]) => void;
  onClearDraft: () => void;
  onGoHome?: () => void;
};

const QUICK_EXAMPLES = [
  "I need a note-taking ap that stores data in a databse with a free version",
  "AB Testing software that connects with WordPress and offers a free trial",
  "I need 360 degree feedback software for confidential peer reviews",
];

export function QueryComposer({
  draft,
  confirmedQuery,
  disableInterpret = false,
  onAnalyze,
  onConfirm,
  onClearDraft,
  onGoHome,
}: QueryComposerProps) {
  const [query, setQuery] = useState(confirmedQuery || "");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disableInterpret || !query.trim()) return;
    onAnalyze(query.trim());
  }

  function handleExample(example: string) {
    if (disableInterpret) return;
    setQuery(example);
    onAnalyze(example);
  }

  return (
    <div className="composer-stack" data-wireframe-label="SEARCH & INTENT PIPELINE">
      <form className="query-composer query-composer-compact" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="product-query">Refine what you need</label>
        <div className="compact-query-row">
          <input
            id="product-query"
            type="text"
            placeholder={
              disableInterpret
                ? "Start or interpret a search from the Home page…"
                : "Describe a new software need or refine your query…"
            }
            value={query}
            disabled={disableInterpret}
            onChange={(event) => setQuery(event.target.value)}
          />
          <button className="primary-button" type="submit" disabled={disableInterpret || !query.trim()}>
            Interpret need <span aria-hidden="true">↗</span>
          </button>
          {disableInterpret && onGoHome && (
            <button type="button" className="quiet-button" onClick={onGoHome}>
              ← Search on Home
            </button>
          )}
        </div>
        {!disableInterpret && (
          <div className="query-footer">
            <div className="quick-examples">
              <span className="query-hint">Try:</span>
              {QUICK_EXAMPLES.map((example, idx) => (
                <button
                  key={example}
                  type="button"
                  className="example-chip"
                  onClick={() => handleExample(example)}
                >
                  {idx === 0 ? "Note-taking + DB" : idx === 1 ? "WordPress A/B testing" : "360° Peer Feedback"}
                </button>
              ))}
            </div>
          </div>
        )}
      </form>

      {!disableInterpret && draft && (
        <InterpretationConfirmCard
          key={draft.originalQuery + draft.correctedQuery}
          draft={draft}
          onConfirm={onConfirm}
          onDismiss={onClearDraft}
        />
      )}
    </div>
  );
}
