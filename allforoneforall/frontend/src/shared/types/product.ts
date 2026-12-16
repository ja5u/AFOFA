export type ProductIdentity = {
  product_id: string;
  name: string;
  url: string;
};

export type UseCaseLink = {
  name: string;
  url?: string;
};

export type ProductOverview = {
  what_is: string[];
  use_cases: UseCaseLink[];
};

export type ProductFeature = {
  name: string;
  description?: string;
  points?: string[];
};

export type PricingPlan = {
  name: string;
  price_label: string;
  amount: number | null;
  currency_symbol?: string;
  billing_basis: string;
  inclusions: string[];
};

export type PricingLink = {
  name: string;
  url: string;
};

export type ProductIntegration = {
  name: string;
  url?: string;
};

export type IntegrationCoverage = {
  reported: number;
  captured: number;
  complete: boolean;
};

export type AvailabilityFlag = {
  label: string;
  available: boolean;
};

export type AudienceChartItem = {
  label: string;
  percent: number;
};

export type AudienceSection = {
  reviews?: number;
  items: AudienceChartItem[];
};

export type ProConItem = {
  heading: string;
  percent: number;
  review_count: number;
  summary: string;
  supporting_details?: string[];
};

export type ProductAlternative = {
  product_id?: string;
  name: string;
  url?: string;
  starting_price_label?: string;
  starting_price_billing?: string[];
  listed_pricing_options?: string[];
};

export type ProductSourceMeta = {
  source_category_page: string;
  listing_page: number;
  scraped_at: string;
  chart_warnings?: string;
};

export type EmbeddingNeighbor = {
  product_id: string;
  name: string;
  similarity: number;
};

export type ProductRecord = {
  identity: ProductIdentity;
  category: string;
  /** Normalized 0..100 feature-description similarity coordinates */
  position: { x: number; y: number };
  embedding_neighbors?: {
    similar: EmbeddingNeighbor[];
    different: EmbeddingNeighbor[];
  } | null;
  /** Number of query conditions matched (0..N) */
  matchedConditions?: string[];
  overview?: ProductOverview;
  pricing: {
    free_trial: boolean | null;
    free_version: boolean | null;
    starting_price_label: string;
    starting_price_amount: number | null;
    starting_price_billing?: string[];
    plans: PricingPlan[];
    links?: PricingLink[];
  };
  features: {
    reported_feature_count: number;
    captured_feature_count?: number;
    summary_points?: string[];
    catalog_entries: ProductFeature[];
  };
  integrations: string[];
  integration_links?: ProductIntegration[];
  integration_coverage?: IntegrationCoverage;
  support_and_training: {
    support: AvailabilityFlag[];
    training: AvailabilityFlag[];
    deployment: AvailabilityFlag[];
    typical_users: AvailabilityFlag[];
  };
  who_uses: {
    intro?: string;
    company_size: AudienceChartItem[];
    company_size_reviews?: number;
    top_industries: AudienceChartItem[];
    top_industries_reviews?: number;
    top_job_functions: AudienceChartItem[];
    top_job_functions_reviews?: number;
  } | null;
  pros_and_cons?: {
    pros?: ProConItem[];
    cons?: ProConItem[];
  };
  alternatives: ProductAlternative[];
  source?: ProductSourceMeta;
  cached_contact_url?: string;
};

export type SearchCondition = {
  id: string;
  field: string;
  label: string;
  operator: string;
  value: string;
};

export type ParsedQueryDraft = {
  originalQuery: string;
  correctedQuery: string;
  categories: string[];
  conditions: SearchCondition[];
};

export type CompareFieldKey =
  | "pricing"
  | "trial"
  | "plans"
  | "features"
  | "integrations"
  | "support"
  | "deployment"
  | "audience"
  | "pros_cons"
  | "use_cases"
  | "overview";

export type AssistantMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  groundedFields?: string[];
};

export type GraphChatMessage = AssistantMessage & {
  matchedProductIds?: string[];
};

export type SessionNote = {
  id: string;
  title: string;
  content: string;
  source: "chat" | "manual" | "imported";
  sourceMessageId?: string;
  productId?: string;
  productName?: string;
  createdAt: string;
};

export type UserProfile = {
  name: string;
  email: string;
  role: string;
  teamSize: string;
  focusPreference: string;
};

export type SavedSession = {
  compareIds?: string[];
  id: string;
  title: string;
  confirmedQuery: string;
  categories: string[];
  categorySlugs?: Record<string, string>;
  conditions?: SearchCondition[];
  graphState?: Record<string, { page?: number; product_ids?: string[]; combine_two_pages?: boolean }>;
  activeCategory?: string;
  selectedProductId?: string | null;
  activePageByCategory: Record<string, number>;
  cacheDaysRemaining: number;
  workspace: "personal" | "temporary";
  createdAt: string;
  qaCount: number;
  chatMessages?: GraphChatMessage[];
  notes?: SessionNote[];
};
