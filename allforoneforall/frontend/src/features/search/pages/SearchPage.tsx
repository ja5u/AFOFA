import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { loadGraphPage, type GraphPage } from "../../../shared/api/assistant";
import type {
  GraphChatMessage,
  SavedSession,
  SearchCondition,
  SessionNote,
} from "../../../shared/types/product";
import { TemporaryAccessNotice } from "../../accounts/components/TemporaryAccessNotice";
import { ChatDock } from "../../product-graph/components/ChatDock";
import { ProductGraph } from "../../product-graph/components/ProductGraph";
import { QueryComposer } from "../components/QueryComposer";

const CompareWorkspaceView = lazy(() => import("../../compare/components/CompareWorkspaceView").then(m => ({ default: m.CompareWorkspaceView })));
const SessionNotesView = lazy(() => import("../../notes/components/SessionNotesView").then(m => ({ default: m.SessionNotesView })));
const ProductDetailPanel = lazy(() => import("../../products/components/ProductDetailPanel").then(m => ({ default: m.ProductDetailPanel })));

type SearchPageProps = {
  initialQuery?: string;
  session: SavedSession | null;
  initialGraphs?: Record<string, GraphPage>;
  tempMinutesLeft: number | null;
  compareIds: string[];
  onToggleCompare: (productId: string) => void;
  onUpdateSession: (patch: Partial<SavedSession>) => void;
  onGoHome: () => void;
  onSwitchToPersonal: () => void;
};

export function SearchPage({
  initialQuery = "",
  session,
  initialGraphs,
  tempMinutesLeft,
  compareIds,
  onToggleCompare,
  onUpdateSession,
  onGoHome,
  onSwitchToPersonal,
}: SearchPageProps) {
  const [aiError, setAiError] = useState("");
  const [graphData, setGraphData] = useState<Record<string, GraphPage>>(() => initialGraphs ?? {});
  const [matchedCategories, setMatchedCategories] = useState<string[]>(session?.categories ?? []);
  const [activeCategory, setActiveCategory] = useState(
    () => session?.activeCategory ?? session?.categories[0] ?? "",
  );
  const [activeConditions] = useState<SearchCondition[]>(session?.conditions ?? []);
  const [workspaceView, setWorkspaceView] = useState<"graph" | "compare" | "notes">("graph");
  const [selectedProductId, setSelectedProductId] = useState<string | null>(
    () => session?.selectedProductId ?? null,
  );
  const [pageByCategory, setPageByCategory] = useState<Record<string, number>>(
    () =>
      session?.activePageByCategory ?? Object.fromEntries((session?.categories ?? []).map((category) => [category, 1])),
  );
  const [notes, setNotes] = useState<SessionNote[]>(() => session?.notes ?? []);

  const activeSlug = session?.categorySlugs?.[activeCategory] ?? "";
  const activeGraph = activeSlug ? graphData[activeSlug] : undefined;
  const rankedProducts = activeGraph?.products ?? [];
  const allCatalogProducts = useMemo(
    () => Object.values(graphData).flatMap((graph) => graph.products),
    [graphData],
  );

  const selectedProduct = useMemo(
    () => allCatalogProducts.find((p) => p.identity.product_id === selectedProductId) ?? null,
    [allCatalogProducts, selectedProductId],
  );

  useEffect(() => {
    if (!session?.categories.length || Object.keys(graphData).length) return;
    let active = true;
    Promise.all(session.categories.map(async (category) => {
      const slug = session.categorySlugs?.[category];
      if (!slug) return null;
      const page = session.activePageByCategory[category] ?? 1;
      return loadGraphPage(session.id, slug, page, false);
    })).then((graphs) => {
      if (!active) return;
      const loaded = Object.fromEntries(graphs.filter((x): x is GraphPage => Boolean(x)).map((graph) => [graph.category_slug, graph]));
      setGraphData(loaded);
      setMatchedCategories(session.categories);
    }).catch((error: unknown) => {
      if (active) setAiError(error instanceof Error ? error.message : "Could not load this saved graph.");
    });
    return () => { active = false; };
  }, [session?.id, session?.categories.join("|"), graphData]);

  const savedNoteSourceIds = useMemo(
    () =>
      notes
        .map((n) => n.sourceMessageId)
        .filter((id): id is string => Boolean(id)),
    [notes],
  );

  function commitNotes(nextNotes: SessionNote[]) {
    setNotes(nextNotes);
    onUpdateSession({ notes: nextNotes });
  }

  function handleSaveMessageAsNote(msg: GraphChatMessage, userPrompt?: string) {
    if (notes.some((n) => n.sourceMessageId === msg.id)) return;
    const primaryPid = msg.matchedProductIds?.[0] ?? selectedProduct?.identity.product_id;
    const primaryProduct = allCatalogProducts.find((p) => p.identity.product_id === primaryPid);
    const title = userPrompt
      ? userPrompt.slice(0, 64)
      : primaryProduct
        ? `${primaryProduct.identity.name} chat takeaway`
        : `${activeCategory} chat takeaway`;

    const note: SessionNote = {
      id: `note-${Date.now()}`,
      title,
      content: msg.text,
      source: "chat",
      sourceMessageId: msg.id,
      productId: primaryProduct?.identity.product_id,
      productName: primaryProduct?.identity.name,
      createdAt: "Saved from chat · Just now",
    };
    commitNotes([note, ...notes]);
  }

  async function handleSelectCategory(cat: string) {
    setActiveCategory(cat);
    const slug = session?.categorySlugs?.[cat];
    let graph = slug ? graphData[slug] : undefined;
    if (!graph && slug && session) {
      try {
        graph = await loadGraphPage(session.id, slug, 1, false);
        setGraphData((previous) => ({ ...previous, [slug]: graph! }));
      } catch (error) {
        setAiError(error instanceof Error ? error.message : "Could not load this category.");
      }
    }
    setSelectedProductId(null);
    onUpdateSession({ activeCategory: cat, selectedProductId: null });
  }

  function handleSelectProduct(pid: string | null) {
    if (!pid) {
      setSelectedProductId(null);
      onUpdateSession({ selectedProductId: null });
      return;
    }
    const target = allCatalogProducts.find((p) => p.identity.product_id === pid);
    let nextCat = activeCategory;
    if (
      target &&
      target.category !== activeCategory &&
      matchedCategories.includes(target.category)
    ) {
      nextCat = target.category;
      setActiveCategory(nextCat);
    }
    setSelectedProductId(pid);
    onUpdateSession({ activeCategory: nextCat, selectedProductId: pid });
  }

  function handleInspectFromOtherView(pid: string) {
    const target = allCatalogProducts.find((p) => p.identity.product_id === pid);
    let nextCat = activeCategory;
    if (target && target.category !== activeCategory && matchedCategories.includes(target.category)) {
      nextCat = target.category;
      setActiveCategory(nextCat);
    }
    setSelectedProductId(pid);
    onUpdateSession({ activeCategory: nextCat, selectedProductId: pid });
    setWorkspaceView("graph");
  }

  const hasSavedConversation = Boolean(
    session?.chatMessages?.some((m) => m.role === "user"),
  );

  return (
    <div id="search" className="search-page">
      <TemporaryAccessNotice
        minutesLeft={tempMinutesLeft}
        onSwitchToPersonal={onSwitchToPersonal}
      />

      {!matchedCategories.length && (
        <>
          <QueryComposer
            draft={null}
            confirmedQuery={session?.confirmedQuery || initialQuery}
            disableInterpret
            onAnalyze={() => {}}
            onConfirm={() => {}}
            onClearDraft={() => {}}
            onGoHome={onGoHome}
          />
        </>
      )}
      {aiError && <p className="error-message" role="alert">{aiError}</p>}

      <div className="workspace-view-bar">
        <div className="workspace-view-tabs" role="tablist" aria-label="Workspace views">
          <button
            type="button"
            role="tab"
            aria-selected={workspaceView === "graph"}
            className={`workspace-view-tab ${workspaceView === "graph" ? "workspace-view-tab-active" : ""}`}
            onClick={() => setWorkspaceView("graph")}
          >
            Graph View
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={workspaceView === "compare"}
            className={`workspace-view-tab ${workspaceView === "compare" ? "workspace-view-tab-active" : ""}`}
            onClick={() => setWorkspaceView("compare")}
          >
            Compare View
            <span className="view-tab-count">{compareIds.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={workspaceView === "notes"}
            className={`workspace-view-tab ${workspaceView === "notes" ? "workspace-view-tab-active" : ""}`}
            onClick={() => setWorkspaceView("notes")}
          >
            Notes
            <span className="view-tab-count">{notes.length}</span>
          </button>
        </div>
      </div>

      <section id="workspace" className="workspace" aria-label="Product discovery workspace">
        {workspaceView === "graph" && (
          <div className="workspace-full">
            <ProductGraph
              categories={matchedCategories}
              activeCategory={activeCategory}
              onSelectCategory={handleSelectCategory}
              products={rankedProducts}
              allCatalogProducts={allCatalogProducts}
              edges={activeGraph?.edges}
              totalConditionCount={activeConditions.length}
              totalPages={activeGraph?.total_pages ?? 0}
              selectedProductId={selectedProductId}
              onSelectProduct={handleSelectProduct}
              compareIds={compareIds}
              pageByCategory={pageByCategory}
              onChangePage={async (cat, page) => {
                const nextPages = { ...pageByCategory, [cat]: page };
                setPageByCategory(nextPages);
                onUpdateSession({ activePageByCategory: nextPages });
                const slug = session?.categorySlugs?.[cat];
                if (!slug || !session) return;
                try {
                  const graph = await loadGraphPage(session.id, slug, page, false);
                  handleSelectProduct(null);
                  setGraphData((previous) => ({ ...previous, [slug]: graph }));
                } catch (error) {
                  setAiError(error instanceof Error ? error.message : "Could not load this graph page.");
                }
              }}
            />

            {selectedProduct && (
              <Suspense fallback={<p role="status">Loading product…</p>}>
              <ProductDetailPanel
                product={selectedProduct}
                isCompared={compareIds.includes(selectedProduct.identity.product_id)}
                compareDisabled={compareIds.length >= 10}
                onToggleCompare={onToggleCompare}
                onClose={() => handleSelectProduct(null)}
                onSelectAlternative={(pid) => {
                  const target = allCatalogProducts.find((p) => p.identity.product_id === pid);
                  if (target) {
                    let nextCat = activeCategory;
                    if (
                      target.category !== activeCategory &&
                      matchedCategories.includes(target.category)
                    ) {
                      nextCat = target.category;
                      setActiveCategory(nextCat);
                    }
                    setSelectedProductId(pid);
                    onUpdateSession({ activeCategory: nextCat, selectedProductId: pid });
                  }
                }}
              />
              </Suspense>
            )}
          </div>
        )}

        <Suspense fallback={<p role="status">Loading view…</p>}>
        {workspaceView === "compare" && (
          <CompareWorkspaceView
            key={activeCategory}
            activeCategory={activeCategory}
            allCatalogProducts={allCatalogProducts}
            compareIds={compareIds}
            onInspectInGraph={handleInspectFromOtherView}
          />
        )}

        {workspaceView === "notes" && (
          <SessionNotesView
            activeCategory={activeCategory}
            notes={notes}
            onAddNotes={(newItems) => commitNotes([...newItems, ...notes])}
            onUpdateNote={(noteId, patch) =>
              commitNotes(notes.map((n) => (n.id === noteId ? { ...n, ...patch } : n)))
            }
            onDeleteNote={(noteId) => commitNotes(notes.filter((n) => n.id !== noteId))}
            onOpenProductInGraph={handleInspectFromOtherView}
          />
        )}
        </Suspense>
      </section>

      {workspaceView === "graph" && rankedProducts.length > 0 && (
        <ChatDock
          key={session?.id}
          activeCategory={activeCategory}
          sessionId={session?.id ?? ""}
          products={rankedProducts.slice(0, 50)}
          sessionProducts={allCatalogProducts.filter((p) => matchedCategories.includes(p.category)).slice(0, 50)}
          allCatalogProducts={allCatalogProducts}
          chatMessages={session?.chatMessages}
          defaultOpen={hasSavedConversation}
          savedNoteSourceIds={savedNoteSourceIds}
          onSaveMessageAsNote={handleSaveMessageAsNote}
          onChatMessagesChange={(messages) =>
            onUpdateSession({
              chatMessages: messages,
              qaCount: messages.filter((m) => m.role === "user").length,
            })
          }
          onFocusProduct={(pid) => handleSelectProduct(pid)}
          offsetForDrawer={Boolean(selectedProduct)}
        />
      )}
    </div>
  );
}
