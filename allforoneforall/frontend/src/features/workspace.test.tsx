import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { SessionNotesView } from "./notes/components/SessionNotesView";
import { GraphChatbot } from "./product-graph/components/GraphChatbot";
import { CompareWorkspaceView } from "./compare/components/CompareWorkspaceView";
import { clusterLayout } from "./product-graph/utils/clusterLayout";
import { askSessionProducts } from "../shared/api/assistant";
import type { ProductRecord } from "../shared/types/product";

vi.mock("../shared/api/assistant", () => ({ askSessionProducts: vi.fn() }));
afterEach(cleanup);

const products = ["Draft", "Render", "Pay"].map((name, i) => ({
  identity: { name, product_id: String(i) },
  category: "CAD",
  pricing: { free_trial: true, free_version: false, starting_price_label: "N/A", plans: [] },
  features: { reported_feature_count: 1, catalog_entries: [{ name: i === 2 ? "Payroll" : "3D" }] },
  overview: { what_is: [], use_cases: [] }, alternatives: [], integrations: [],
})) as unknown as ProductRecord[];

it("connects related products without inventing links for an outlier", () => {
  const { layoutNodes, links } = clusterLayout(products, []);
  expect(links).toHaveLength(1);
  expect([links[0].source, links[0].target].sort()).toEqual(["0", "1"]);
  expect(layoutNodes).toHaveLength(3);
  for (const node of layoutNodes) expect(Number.isFinite(node.x + node.y)).toBe(true);
});

it("blocks blank notes and saves trimmed content with a category title", async () => {
  const add = vi.fn();
  const user = userEvent.setup();
  render(<SessionNotesView activeCategory="CAD" notes={[]} onAddNotes={add}
    onUpdateNote={vi.fn()} onDeleteNote={vi.fn()} onOpenProductInGraph={vi.fn()} />);
  const body = screen.getByLabelText("Note content");
  const save = screen.getByRole("button", { name: /Save Note/ });
  await user.type(body, "   ");
  expect(save).toBeDisabled();
  await user.type(body, "Check licenses ");
  await user.click(save);
  expect(add).toHaveBeenCalledWith([expect.objectContaining({
    source: "manual", title: "CAD note", content: "Check licenses",
  })]);
  expect(body).toHaveValue("");
});

it("requires a second product before comparison", () => {
  render(<CompareWorkspaceView activeCategory="CAD" allCatalogProducts={products}
    compareIds={["0"]} onInspectInGraph={vi.fn()} />);
  expect(screen.getByRole("button", {name: /Compare .* products side by side/i})).toBeDisabled();
});

it("sends only visible product IDs and renders a count without product chips", async () => {
  const user = userEvent.setup();
  vi.mocked(askSessionProducts).mockResolvedValueOnce({
    id: "answer", answer: "2 products.", matched_product_ids: ["0", "1"], grounded_fields: [],
  });
  render(<GraphChatbot sessionId="demo" products={products.slice(0, 2)}
    allCatalogProducts={products} activeCategory="CAD" onFocusProduct={vi.fn()} defaultOpen />);
  await user.type(screen.getByLabelText("Ask ALi"), "How many products?");
  await user.click(screen.getByRole("button", {name: "Send message"}));
  expect(askSessionProducts).toHaveBeenCalledWith("demo", "How many products?", ["0", "1"]);
  expect(await screen.findByText("2 products.")).toBeVisible();
  expect(screen.queryByTitle("Inspect product in graph")).toBeNull();
});
