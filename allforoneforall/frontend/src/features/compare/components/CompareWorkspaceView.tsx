import { VendorContactLink } from "../../contacts/components/VendorContactLink";
import { useMemo, useState } from "react";
import { getProductVisual } from "../../../shared/data/demoCatalog";
import type { CompareFieldKey, ProductRecord } from "../../../shared/types/product";

type CompareWorkspaceViewProps = {
  activeCategory: string;
  allCatalogProducts: ProductRecord[];
  compareIds: string[];
  onInspectInGraph: (productId: string) => void;
};

type CompareColumnOption = {
  key: CompareFieldKey;
  label: string;
  hint: string;
};

const COMPARE_COLUMNS: CompareColumnOption[] = [
  { key: "trial", label: "Free Version & Trial", hint: "Bold emerald / orange status" },
  { key: "pricing", label: "Starting Price", hint: "Amount & billing basis" },
  { key: "features", label: "Features & Highlights", hint: "Counts & top specs" },
  { key: "integrations", label: "Integrations", hint: "Connected tools & coverage" },
  { key: "plans", label: "Pricing Plans", hint: "Tier prices & inclusions" },
  { key: "pros_cons", label: "Pros & Cons", hint: "Review highlights" },
  { key: "support", label: "Support & Training", hint: "Channels & onboarding" },
  { key: "deployment", label: "Deployment & Users", hint: "Cloud/on-prem & team sizes" },
  { key: "audience", label: "Who Uses", hint: "Company size & industries" },
  { key: "use_cases", label: "Use Cases", hint: "Listed category tags" },
  { key: "overview", label: "Overview Summary", hint: "What the product does" },
];

const DEFAULT_COLUMNS: CompareFieldKey[] = [
  "trial",
  "pricing",
  "features",
  "integrations",
];

export function CompareWorkspaceView({
  activeCategory,
  allCatalogProducts,
  compareIds,
  onInspectInGraph,
}: CompareWorkspaceViewProps) {
  const [stage, setStage] = useState<"pick" | "compare">("pick");
  const [chosenColumns, setChosenColumns] = useState<CompareFieldKey[]>(DEFAULT_COLUMNS);
  const [pickedProductIds, setPickedProductIds] = useState<string[]>(() => [...compareIds]);

  const pickedProducts = useMemo(
    () =>
      allCatalogProducts.filter((p) => pickedProductIds.includes(p.identity.product_id)),
    [allCatalogProducts, pickedProductIds],
  );

  const activeColumns = useMemo(
    () => COMPARE_COLUMNS.filter((c) => chosenColumns.includes(c.key)),
    [chosenColumns],
  );

  function toggleColumn(key: CompareFieldKey) {
    setChosenColumns((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key],
    );
  }

  function toggleProduct(productId: string) {
    setPickedProductIds((prev) =>
      prev.includes(productId)
        ? prev.filter((id) => id !== productId)
        : [...prev, productId],
    );
  }

  function applyScopePreset(preset: "tray") {
    if (preset === "tray") {
      setPickedProductIds(compareIds);
    }
  }

  function renderCell(product: ProductRecord, key: CompareFieldKey) {
    switch (key) {
      case "trial":
        return (
          <div className="cmp-pill-row">
            <span
              className={`status-pill ${
                product.pricing.free_version ? "status-pill-free-version" : "cmp-pill-muted"
              }`}
            >
              {product.pricing.free_version === null ? "Free version · N/A" : product.pricing.free_version ? "✓ Free version" : "– No free version"}
            </span>
            <span
              className={`status-pill ${
                product.pricing.free_trial ? "status-pill-free-trial" : "cmp-pill-muted"
              }`}
            >
              {product.pricing.free_trial === null ? "Free trial · N/A" : product.pricing.free_trial ? "✓ Free trial" : "– No free trial"}
            </span>
          </div>
        );

      case "pricing":
        return (
          <div className="cmp-cell-stack">
            <strong className="cmp-price-main">{product.pricing.starting_price_label}</strong>
            {product.pricing.starting_price_billing &&
              product.pricing.starting_price_billing.length > 0 && (
                <span className="muted-inline">
                  {product.pricing.starting_price_billing.join(" / ")}
                </span>
              )}
          </div>
        );

      case "features": {
        return (
          <div className="cmp-cell-stack">
            <span className="cmp-count-badge">
              {product.features.reported_feature_count} features
            </span>
            <div className="chip-row">
              {product.features.catalog_entries.slice(0, 4).map((feat) => (
                <span key={feat.name} className="neutral-chip">
                  {feat.name}
                </span>
              ))}
            </div>
          </div>
        );
      }

      case "integrations":
        return (
          <div className="cmp-cell-stack">

            <div className="chip-row">
              {product.integrations.length > 0 ? (
                product.integrations.slice(0, 5).map((name) => (
                  <span key={name} className="neutral-chip">
                    {name}
                  </span>
                ))
              ) : (
                <span className="muted-inline">N/A</span>
              )}
            </div>
          </div>
        );

      case "plans":
        return product.pricing.plans.length > 0 ? (
          <div className="cmp-cell-stack">
            {product.pricing.plans.slice(0, 3).map((plan) => (
              <div key={plan.name} className="cmp-mini-plan">
                <span>
                  <strong>{plan.name}</strong> · {plan.price_label}
                </span>
                <small>{plan.billing_basis}</small>
              </div>
            ))}
          </div>
        ) : (
          <span className="muted-inline">N/A</span>
        );

      case "pros_cons":
        if (!product.pros_and_cons?.pros?.length && !product.pros_and_cons?.cons?.length) {
          return <span className="muted-inline">N/A</span>;
        }
        return (
          <div className="cmp-cell-stack">
            {product.pros_and_cons.pros?.[0] ? (
              <div className="cmp-sent-line">
                <span className="sentiment-tag sentiment-tag-pro">
                  PRO {product.pros_and_cons.pros[0].percent}%
                </span>
                <span>{product.pros_and_cons.pros[0].heading}</span>
              </div>
            ) : null}
            {product.pros_and_cons.cons?.[0] ? (
              <div className="cmp-sent-line">
                <span className="sentiment-tag sentiment-tag-con">
                  CON {product.pros_and_cons.cons[0].percent}%
                </span>
                <span>{product.pros_and_cons.cons[0].heading}</span>
              </div>
            ) : null}
          </div>
        );

      case "support": {
        const supportOk = product.support_and_training.support
          .filter((s) => s.available)
          .map((s) => s.label);
        const trainingOk = product.support_and_training.training
          .filter((t) => t.available)
          .map((t) => t.label);
        return (
          <div className="cmp-cell-stack">
            <span>
              <strong>Support:</strong> {supportOk.join(", ") || "N/A"}
            </span>
            <span>
              <strong>Training:</strong> {trainingOk.join(", ") || "N/A"}
            </span>
          </div>
        );
      }

      case "deployment": {
        const deployOk = product.support_and_training.deployment
          .filter((d) => d.available)
          .map((d) => d.label);
        const usersOk = product.support_and_training.typical_users
          .filter((u) => u.available)
          .map((u) => u.label);
        return (
          <div className="cmp-cell-stack">
            <span>
              <strong>Deploy:</strong> {deployOk.join(", ") || "N/A"}
            </span>
            <span>
              <strong>Users:</strong> {usersOk.join(", ") || "N/A"}
            </span>
          </div>
        );
      }

      case "audience":
        if (!product.who_uses?.company_size.length) {
          return <span className="muted-inline">N/A</span>;
        }
        return (
          <div className="cmp-cell-stack">
            {product.who_uses.company_size.map((c) => (
              <div key={c.label} className="cmp-bar-mini">
                <div className="bar-labels">
                  <span>{c.label}</span>
                  <span>{c.percent}%</span>
                </div>
                <div className="bar-track">
                  <div className="bar-fill" style={{ width: `${c.percent}%` }} />
                </div>
              </div>
            ))}
          </div>
        );

      case "use_cases":
        return product.overview?.use_cases?.length ? (
          <div className="chip-row">
            {product.overview.use_cases.map((uc) => (
              <span key={uc.name} className="usecase-chip">
                {uc.name}
              </span>
            ))}
          </div>
        ) : (
          <span className="neutral-chip">{product.category}</span>
        );

      case "overview":
        return (
          <p className="muted-copy">
            {product.overview?.what_is?.[0] ?? "N/A"}
          </p>
        );
    }
  }

  if (stage === "pick") {
    const canCompare = activeColumns.length >= 1 && pickedProducts.length >= 2;

    return (
      <section className="panel compare-picker-panel" aria-label="Configure comparison columns">
        <div className="compare-picker-header">
          <div>
            <span className="panel-label">
              STEP 1 OF 2 · CONFIGURE COMPARE VIEW{activeCategory ? ` · ${activeCategory.toUpperCase()}` : ""}
            </span>
            <h2>Choose which columns you want to compare</h2>
            <p className="muted-copy">
              {!canCompare
                ? "Select at least 1 column and 2 products below to compare side by side."
                : `Ready to compare ${pickedProducts.length} products side by side across ${activeColumns.length} chosen columns.`}
            </p>
          </div>

          <button
            type="button"
            className="primary-button"
            disabled={!canCompare}
            onClick={() => setStage("compare")}
          >
            Compare {pickedProducts.length} products side by side →
          </button>
        </div>

        <div className="compare-picker-block">
          <div className="box-head-row">
            <span className="mini-heading">
              1. Columns to include ({chosenColumns.length} selected)
            </span>
            <div className="compare-quick-links">
              <button
                type="button"
                className="text-button"
                onClick={() => setChosenColumns(COMPARE_COLUMNS.map((c) => c.key))}
              >
                Select all ({COMPARE_COLUMNS.length})
              </button>
              <button
                type="button"
                className="text-button"
                onClick={() => setChosenColumns(DEFAULT_COLUMNS)}
              >
                Defaults
              </button>
              <button
                type="button"
                className="text-button"
                onClick={() => setChosenColumns([])}
              >
                Clear
              </button>
            </div>
          </div>

          <div className="column-picker-grid">
            {COMPARE_COLUMNS.map((col) => {
              const checked = chosenColumns.includes(col.key);
              return (
                <button
                  key={col.key}
                  type="button"
                  role="checkbox"
                  aria-checked={checked}
                  className={`column-pick-card ${checked ? "column-pick-card-active" : ""}`}
                  onClick={() => toggleColumn(col.key)}
                >
                  <span className="column-check-box" aria-hidden="true">
                    {checked ? "✓" : ""}
                  </span>
                  <span className="column-pick-copy">
                    <strong>{col.label}</strong>
                    <small>{col.hint}</small>
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="compare-picker-block">
          <div className="box-head-row">
            <span className="mini-heading">
              2. Products to show side by side ({pickedProducts.length} selected)
            </span>
            <div className="compare-quick-links">
              {compareIds.length > 0 && (
                <button
                  type="button"
                  className="mini-chip"
                  onClick={() => applyScopePreset("tray")}
                >
                  My compare list ({compareIds.length})
                </button>
              )}
              <button
                type="button"
                className="mini-chip"
                onClick={() => setPickedProductIds([])}
              >
                Clear selection
              </button>
            </div>
          </div>

          <div className="product-pick-grid">
            {allCatalogProducts.map((prod) => {
              const pid = prod.identity.product_id;
              const selected = pickedProductIds.includes(pid);
              const visual = getProductVisual(prod.identity.name);
              return (
                <button
                  key={pid}
                  type="button"
                  role="checkbox"
                  aria-checked={selected}
                  className={`product-pick-chip ${selected ? "product-pick-chip-active" : ""}`}
                  onClick={() => toggleProduct(pid)}
                >
                  <span className="product-pick-dot" style={{ background: visual.color }}>
                    {visual.monogram}
                  </span>
                  <span className="product-pick-meta">
                    <strong>{prod.identity.name}</strong>
                    <small>{prod.category}</small>
                  </span>
                  <span className="product-pick-check">{selected ? "✓" : "+"}</span>
                </button>
              );
            })}
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="panel compare-side-panel" aria-label="Side-by-side product comparison">
      <div className="compare-side-toolbar">
        <div>
          <span className="panel-label">SIDE-BY-SIDE COMPARISON</span>
          <h2>
            {pickedProducts.length} products across {activeColumns.length} chosen columns
          </h2>
        </div>

        <div className="compare-side-actions">
          <button
            type="button"
            className="quiet-button"
            onClick={() => setStage("pick")}
          >
            ← Change columns / products
          </button>
        </div>
      </div>

      {pickedProducts.length < 2 ? (
        <div className="compare-empty-state">
          <p className="muted-copy">Select at least 2 products to compare side by side.</p>
          <button type="button" className="primary-button" onClick={() => setStage("pick")}>
            Choose products &amp; columns
          </button>
        </div>
      ) : (
        <div className="compare-table-scroll">
          <table className="compare-side-table">
            <thead>
              <tr>
                <th className="sticky-col-head">Column</th>
                {pickedProducts.map((p) => {
                  const visual = getProductVisual(p.identity.name);
                  return (
                    <th key={p.identity.product_id} className="product-col-head">
                      <div className="col-head-card">
                        <div className="col-head-top">
                          <span
                            className="col-brand-badge"
                            style={{ background: visual.color }}
                          >
                            {visual.monogram}
                          </span>
                          <div className="col-brand-titles">
                            <strong>{p.identity.name}</strong>
                            <small>{p.category}</small>
                          </div>
                          <button
                            type="button"
                            className="col-remove-btn"
                            title={`Remove ${p.identity.name}`}
                            aria-label={`Remove ${p.identity.name}`}
                            onClick={() => toggleProduct(p.identity.product_id)}
                          >
                            ×
                          </button>
                        </div>
                        <button
                          type="button"
                          className="text-button col-inspect-btn"
                          onClick={() => onInspectInGraph(p.identity.product_id)}
                        >
                          Open in Graph →
                        </button>
                      </div>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {activeColumns.map((col) => (
                <tr key={col.key}>
                  <th scope="row" className="sticky-field-col">
                    <span>{col.label}</span>
                  </th>
                  {pickedProducts.map((p) => (
                    <td key={`${col.key}-${p.identity.product_id}`}>
                      {renderCell(p, col.key)}
                    </td>
                  ))}
                </tr>
              ))}
              <tr>
                <th scope="row">Contact</th>
                {pickedProducts.map(p => (
                  <td key={p.identity.product_id}><VendorContactLink product={p} /></td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
