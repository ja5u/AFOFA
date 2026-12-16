from unittest.mock import patch

from apps.product_graph.services.builder import attach_embedding_graph_data


def test_graph_limits_clusters_and_avoids_unrelated_links(settings):
    settings.EMBEDDING_MATCH_CUTOFF = 0.8
    rows = [{"product_id": str(i), "details": {"features": {"catalog_entries": [
        {"name": "Payroll" if i == 10 else "CAD"}
    ]}}} for i in range(11)]
    groups = {row["product_id"]: {row["product_id"]} for row in rows}
    with patch("apps.product_graph.services.builder._load_product_vectors", return_value={}):
        edges = attach_embedding_graph_data(rows)
    for edge in edges:
        left, right = groups[edge["source"]], groups[edge["target"]]
        assert left.isdisjoint(right)
        for key in left | right:
            groups[key] = left | right
    assert groups["10"] == {"10"}
    assert max(map(len, groups.values())) == 9
    assert len(edges) == 8
