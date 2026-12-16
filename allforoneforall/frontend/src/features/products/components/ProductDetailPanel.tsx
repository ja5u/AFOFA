import { useMemo, useState } from "react";
import { getProductVisual } from "../../../shared/data/demoCatalog";
import type { ProductRecord } from "../../../shared/types/product";
import { VendorContactLink } from "../../contacts/components/VendorContactLink";

type ProductDetailPanelProps = {
  product: ProductRecord;
  isCompared: boolean;
  compareDisabled: boolean;
  onToggleCompare: (productId: string) => void;
  onSelectAlternative: (productId: string) => void;
  onClose: () => void;
};

type SectionTab = "overview" | "features" | "pricing" | "audience" | "alternatives";

export function ProductDetailPanel({
  product,
  isCompared,
  compareDisabled,
  onToggleCompare,
  onSelectAlternative,
  onClose,
}: ProductDetailPanelProps) {
  const [tab, setTab] = useState<SectionTab>("overview");
  const [expandedOverviewIds, setExpandedOverviewIds] = useState<string[]>([]);
  const [featureQuery, setFeatureQuery] = useState("");

  const pid = product.identity.product_id;
  const overviewExpanded = expandedOverviewIds.includes(pid);
  const visual = getProductVisual(product.identity.name);

  const paragraphs = product.overview?.what_is?.length
    ? product.overview.what_is
    : [];
  const visibleParagraphs = overviewExpanded ? paragraphs : paragraphs.slice(0, 2);

  const reportedCount = product.features.reported_feature_count;
  const filteredFeatures = useMemo(() => {
    const q = featureQuery.trim().toLowerCase();
    if (!q) return product.features.catalog_entries;
    return product.features.catalog_entries.filter((f) => {
      const text = [f.name, f.description ?? "", ...(f.points ?? [])].join(" ").toLowerCase();
      return text.includes(q);
    });
  }, [product.features.catalog_entries, featureQuery]);

  const integrationItems = product.integration_links?.length
    ? product.integration_links
    : product.integrations.map((name) => ({ name, url: undefined }));


  function toggleOverviewExpand() {
    setExpandedOverviewIds((prev) =>
      prev.includes(pid) ? prev.filter((id) => id !== pid) : [...prev, pid],
    );
  }

  return (
    <aside
      className="panel detail-panel detail-panel-filled"
      aria-label="Product details"
      data-wireframe-label="PRODUCT DETAIL INSPECTOR"
    >
      <div className="detail-header">
        <div className="detail-title-group">
          <span className="detail-brand-tile" style={{ background: visual.color }}>
            {visual.monogram}
          </span>
          <div className="detail-heading-col">
            <div className="detail-kicker-row">
              <span className="panel-label">
                {product.category.toUpperCase()}
              </span>
            </div>
            <h3>{product.identity.name}</h3>
            <div className="detail-submeta">
              <span>{reportedCount} features</span>
            </div>
          </div>
        </div>

        <div className="detail-header-actions">
          <button
            type="button"
            className={`quiet-button ${isCompared ? "quiet-button-active" : ""}`}
            disabled={!isCompared && compareDisabled}
            onClick={() => onToggleCompare(pid)}
          >
            {isCompared ? "✓ Comparing" : "+ Compare"}
          </button>
          <button
            type="button"
            className="detail-close-btn"
            onClick={onClose}
            aria-label="Deselect product"
            title="Deselect product"
          >
            ×
          </button>
        </div>
      </div>

      <div className="badge-strip">
        {product.pricing.free_version && (
          <span className="status-pill status-pill-free-version">Free version</span>
        )}
        {product.pricing.free_trial && (
          <span className="status-pill status-pill-free-trial">Free trial</span>
        )}
        <span className="status-pill status-pill-price">
          {product.pricing.starting_price_label || "N/A"}
          {product.pricing.starting_price_billing?.length
            ? ` · ${product.pricing.starting_price_billing.join(" / ")}`
            : ""}
        </span>
      </div>

      <div className="detail-tabs" role="tablist">
        {(
          [
            ["overview", "Overview"],
            ["features", `Features (${product.features.catalog_entries.length})`],
            ["pricing", "Pricing & Setup"],
            ["audience", "Who uses"],
            ["alternatives", `Alternatives (${product.alternatives.length})`],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            className={`detail-tab ${tab === key ? "detail-tab-active" : ""}`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="detail-body">
        {tab === "overview" && (
          <div className="detail-section-stack">
            {product.matchedConditions && product.matchedConditions.length > 0 && (
              <div className="detail-box">
                <span className="mini-heading">
                  Matched search requirements ({product.matchedConditions.length})
                </span>
                <div className="chip-row">
                  {product.matchedConditions.map((m) => (
                    <span key={m} className="match-tag">✓ {m}</span>
                  ))}
                </div>
              </div>
            )}

            <div className="detail-box">
              <div className="box-head-row">
                <span className="mini-heading">What is {product.identity.name}</span>
                {paragraphs.length > 2 && (
                  <button type="button" className="text-button" onClick={toggleOverviewExpand}>
                    {overviewExpanded ? "Show less" : `Show all (${paragraphs.length})`}
                  </button>
                )}
              </div>
              <div className="overview-paragraphs">
                {visibleParagraphs.length ? visibleParagraphs.map((para, idx) => (
                  <p key={idx} className="detail-desc">{para}</p>
                )) : <p className="muted-copy">N/A</p>}
              </div>
            </div>

            {product.overview?.use_cases && product.overview.use_cases.length > 0 && (
              <div className="detail-box">
                <span className="mini-heading">
                  Use cases &amp; categories ({product.overview.use_cases.length})
                </span>
                <div className="chip-row">
                  {product.overview.use_cases.map((uc) => (
                    <span key={uc.name} className="usecase-chip">{uc.name}</span>
                  ))}
                </div>
              </div>
            )}

            {product.embedding_neighbors &&
              (product.embedding_neighbors.similar.length > 0 ||
                product.embedding_neighbors.different.length > 0) && (
                <div className="detail-box">
                  <span className="mini-heading">Related products</span>
                  {product.embedding_neighbors.similar.length > 0 && (
                    <div className="emb-group">
                      <small className="emb-label emb-label-sim">Closest / Most Similar</small>
                      <div className="chip-row">
                        {product.embedding_neighbors.similar.map((item) => (
                          <button
                            key={`sim-${item.product_id}`}
                            type="button"
                            className="emb-chip emb-chip-sim"
                            onClick={() => onSelectAlternative(item.product_id)}
                          >
                            {item.name} · {Math.round(item.similarity * 100)}%
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {product.embedding_neighbors.different.length > 0 && (
                    <div className="emb-group">
                      <small className="emb-label emb-label-diff">Most Different in Category</small>
                      <div className="chip-row">
                        {product.embedding_neighbors.different.map((item) => (
                          <button
                            key={`diff-${item.product_id}`}
                            type="button"
                            className="emb-chip emb-chip-diff"
                            onClick={() => onSelectAlternative(item.product_id)}
                          >
                            {item.name} · {Math.round(item.similarity * 100)}%
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

            {product.pros_and_cons && (
              <div className="detail-box">
                <span className="mini-heading">Pros &amp; cons from reviews</span>
                {product.pros_and_cons.pros?.length || product.pros_and_cons.cons?.length ? (
                  <div className="sentiment-stack">
                    {product.pros_and_cons.pros?.map((item) => (
                      <div key={item.heading} className="sentiment-card sentiment-pro">
                        <div className="sentiment-head">
                          <span className="sentiment-tag sentiment-tag-pro">PRO · {item.percent}%</span>
                          <span className="sentiment-reviews">{item.review_count} reviews</span>
                        </div>
                        <strong>{item.heading}</strong>
                        <p className="muted-copy">{item.summary}</p>
                        {item.supporting_details && item.supporting_details.length > 0 && (
                          <ul className="compact-list sentiment-bullets">
                            {item.supporting_details.map((d) => (
                              <li key={d}>{d}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                    {product.pros_and_cons.cons?.map((item) => (
                      <div key={item.heading} className="sentiment-card sentiment-con">
                        <div className="sentiment-head">
                          <span className="sentiment-tag sentiment-tag-con">CON · {item.percent}%</span>
                          <span className="sentiment-reviews">{item.review_count} reviews</span>
                        </div>
                        <strong>{item.heading}</strong>
                        <p className="muted-copy">{item.summary}</p>
                        {item.supporting_details && item.supporting_details.length > 0 && (
                          <ul className="compact-list sentiment-bullets">
                            {item.supporting_details.map((d) => (
                              <li key={d}>{d}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted-copy">N/A</p>
                )}
              </div>
            )}
            {!product.pros_and_cons && (
              <div className="detail-box">
                <span className="mini-heading">Pros &amp; cons from reviews</span>
                <p className="muted-copy">N/A</p>
              </div>
            )}

            <div className="detail-box">
              <div className="box-head-row">
                <span className="mini-heading">
                  Integrations ({integrationItems.length})
                </span>

              </div>
              {integrationItems.length > 0 ? (
                <div className="chip-row">
                  {integrationItems.map((item) =>
                    <span key={item.name} className="neutral-chip">{item.name}</span>,
                  )}
                </div>
              ) : (
                <p className="muted-copy">N/A</p>
              )}
            </div>

          </div>
        )}

        {tab === "features" && (
          <div className="detail-section-stack">
            {product.features.summary_points && product.features.summary_points.length > 0 && (
              <div className="detail-box summary-points-box">
                <span className="mini-heading">Priority feature highlights</span>
                <ul className="compact-list">
                  {product.features.summary_points.map((pt, idx) => (
                    <li key={idx}>{pt}</li>
                  ))}
                </ul>
              </div>
            )}

            {product.features.catalog_entries.length > 4 && (
              <div className="feature-filter-wrap">
                <input
                  type="search"
                  className="feature-filter-input"
                  value={featureQuery}
                  onChange={(e) => setFeatureQuery(e.target.value)}
                  placeholder={`Filter ${product.features.catalog_entries.length} features…`}
                  aria-label="Filter product features"
                />
              </div>
            )}

            {filteredFeatures.length > 0 ? (
              filteredFeatures.map((feat) => (
                <div key={feat.name} className="detail-box">
                  <strong>{feat.name}</strong>
                  {feat.points && feat.points.length > 0 ? (
                    <ul className="compact-list">
                      {feat.points.map((pt, i) => (
                        <li key={i}>{pt}</li>
                      ))}
                    </ul>
                  ) : feat.description ? (
                    <p className="muted-copy">{feat.description}</p>
                  ) : <p className="muted-copy">N/A</p>}
                </div>
              ))
            ) : (
              <div className="detail-box">
                <p className="muted-copy">{featureQuery ? `No features match "${featureQuery}".` : "N/A"}</p>
              </div>
            )}
          </div>
        )}

        {tab === "pricing" && (
          <div className="detail-section-stack">
            <div className="detail-box pricing-summary-box">
              <div className="box-head-row">
                <span className="mini-heading">Pricing</span>
              </div>
              <div className="badge-strip">
                <span
                  className={`status-pill ${
                    product.pricing.free_version === true ? "status-pill-free-version" : ""
                  }`}
                >
                  {product.pricing.free_version === null ? "Free version · N/A" : product.pricing.free_version ? "✓ Free version" : "– No free version"}
                </span>
                <span
                  className={`status-pill ${
                    product.pricing.free_trial === true ? "status-pill-free-trial" : ""
                  }`}
                >
                  {product.pricing.free_trial === null ? "Free trial · N/A" : product.pricing.free_trial ? "✓ Free trial" : "– No free trial"}
                </span>
                <span className="status-pill">
                  Starting: {product.pricing.starting_price_label || "N/A"}
                </span>
              </div>
            </div>

            {product.pricing.plans.length > 0 ? (
              product.pricing.plans.map((plan) => (
                <div key={plan.name} className="detail-box">
                  <div className="plan-head">
                    <strong>{plan.name}</strong>
                    <span className="plan-price">
                      {plan.price_label} <small>{plan.billing_basis}</small>
                    </span>
                  </div>
                  <ul className="compact-list">
                    {plan.inclusions.map((inc) => (
                      <li key={inc}>{inc}</li>
                    ))}
                  </ul>
                </div>
              ))
            ) : (
              <div className="detail-box">
                <span className="mini-heading">Plans</span>
                <p className="muted-copy">
                  N/A
                </p>
              </div>
            )}

            {[
              ["Support", product.support_and_training.support],
              ["Training", product.support_and_training.training],
              ["Deployment", product.support_and_training.deployment],
              ["Typical users", product.support_and_training.typical_users],
            ].map(([heading, flags]) => (
              <div key={heading as string} className="detail-box">
                <span className="mini-heading">{heading as string}</span>
                <div className="flag-grid">
                  {(flags as typeof product.support_and_training.support).length ? (flags as typeof product.support_and_training.support).map((flag) => (
                    <span key={flag.label} className={flag.available ? "flag-yes" : "flag-no"}>
                      {flag.available == null ? "N/A" : flag.available ? "✓" : "–"} {flag.label}
                    </span>
                  )) : <span className="muted-copy">N/A</span>}
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === "audience" && (
          <div className="detail-section-stack">
            {product.who_uses ? (
              <>
                {product.who_uses.intro && (
                  <div className="audience-intro-banner">{product.who_uses.intro}</div>
                )}
                {[
                  [
                    "Company size",
                    product.who_uses.company_size,
                    product.who_uses.company_size_reviews,
                  ],
                  [
                    "Top industries",
                    product.who_uses.top_industries,
                    product.who_uses.top_industries_reviews,
                  ],
                  [
                    "Top job functions",
                    product.who_uses.top_job_functions,
                    product.who_uses.top_job_functions_reviews,
                  ],
                ].map(([heading, items, reviews]) => (
                  <div key={heading as string} className="detail-box">
                    <div className="box-head-row">
                      <span className="mini-heading">{heading as string}</span>
                      {typeof reviews === "number" && (
                        <span className="coverage-pill">{reviews} reviews</span>
                      )}
                    </div>
                    <div className="bar-list">
                      {(items as typeof product.who_uses.company_size).length ? (items as typeof product.who_uses.company_size).map((item) => (
                        <div key={item.label} className="bar-row">
                          <div className="bar-labels">
                            <span>{item.label}</span>
                            <span>{item.percent}%</span>
                          </div>
                          <div className="bar-track">
                            <div className="bar-fill" style={{ width: `${item.percent}%` }} />
                          </div>
                        </div>
                      )) : <p className="muted-copy">N/A</p>}
                    </div>
                  </div>
                ))}
              </>
            ) : (
              <div className="detail-box">
                <span className="mini-heading">Audience</span>
                <p className="muted-copy">N/A</p>
              </div>
            )}

            <div className="detail-box">
              <span className="mini-heading">Listed typical users</span>
              <div className="flag-grid">
                {!product.support_and_training.typical_users.length && "N/A"}
                {product.support_and_training.typical_users.map((flag) => (
                  <span key={flag.label} className={flag.available ? "flag-yes" : "flag-no"}>
                    {flag.available == null ? "N/A" : flag.available ? "✓" : "–"} {flag.label}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === "alternatives" && (
          <div className="detail-section-stack">
            {!product.alternatives.length && <p className="muted-copy">N/A</p>}
            {product.alternatives.map((alt) => {
              const hasFreeVer = alt.listed_pricing_options?.some((o) =>
                o.toLowerCase().includes("free version"),
              );
              const hasFreeTrial = alt.listed_pricing_options?.some((o) =>
                o.toLowerCase().includes("free trial"),
              );
              const cardBody = (
                <>
                  <div className="alt-card-top">
                    <strong>{alt.name}</strong>

                  </div>

                  {(alt.starting_price_label || hasFreeVer || hasFreeTrial) && (
                    <div className="alt-pricing-row">
                  {alt.starting_price_label && alt.starting_price_label !== "Not listed" && (
                        <span className="alt-price-chip">
                          {alt.starting_price_label}
                          {alt.starting_price_billing?.length
                            ? ` · ${alt.starting_price_billing.join(" / ")}`
                            : ""}
                        </span>
                      )}
                      {hasFreeVer && (
                        <span className="node-access-tag node-access-free">Free version</span>
                      )}
                      {hasFreeTrial && (
                        <span className="node-access-tag node-access-trial">Free trial</span>
                      )}
                    </div>
                  )}
                  {alt.listed_pricing_options?.length ? (
                    <ul className="compact-list">
                      {alt.listed_pricing_options.map((option) => <li key={option}>{option}</li>)}
                    </ul>
                  ) : null}

                </>
              );

              if (alt.product_id) {
                return (
                  <button
                    key={alt.product_id}
                    type="button"
                    className="alt-card-button"
                    onClick={() => onSelectAlternative(alt.product_id!)}
                  >
                    {cardBody}
                  </button>
                );
              }

              return (
                <div key={alt.name} className="alt-card-button">{cardBody}</div>
              );
            })}
          </div>
        )}
      </div>

      <div className="detail-footer">
        <VendorContactLink key={pid} product={product} />
      </div>
    </aside>
  );
}
