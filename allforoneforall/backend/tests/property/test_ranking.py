from unittest.mock import patch

import pytest
from hypothesis import given, settings, strategies as st

from apps.search.services.product_search import search_category

flag = st.one_of(st.none(), st.booleans())


@pytest.mark.property
@settings(max_examples=60, deadline=None)
@given(st.lists(st.tuples(flag, flag), max_size=45), st.integers(1, 12))
def test_matches_first_and_pagination_preserves_every_product(flags, size):
    rows = [
        {"product_id": str(i), "name": f"CAD {i}", "category": "CAD",
         "details": {"pricing": {"free_trial": trial, "free_version": free}}}
        for i, (trial, free) in enumerate(flags)
    ]
    filters = [{"field": "pricing." + key, "operator": "equals", "value": "true"}
               for key in ("free_trial", "free_version")]
    with patch("apps.search.services.product_search.products_for_category", return_value=rows):
        def page(n, combine=False):
            return search_category("cad", filters, page=n, page_size=size,
                                   combine_two_pages=combine)["products"]

        pages = [page(n) for n in range(1, len(rows) // size + 2)]
        assert page(1, True) == page(1) + page(2)
    flat = [row for group in pages for row in group]
    assert sorted(int(row["product_id"]) for row in flat) == list(range(len(rows)))
    scores = [len(row["matched_conditions"]) for row in flat]
    assert scores == sorted((pair.count(True) for pair in flags), reverse=True)
    for row in flat:
        pair = flags[int(row["product_id"])]
        assert row["matched_conditions"] == [i for i, value in enumerate(pair) if value is True]
