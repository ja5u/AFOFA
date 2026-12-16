from __future__ import annotations

import csv
import json
import os
from tempfile import NamedTemporaryFile
from pathlib import Path

from ..domain.models import Category, Product
from ..domain.urls import slugify


class MarkdownStore:
    """Writes one .md file per product under <output>/<category_slug>/ (atomic replace)."""

    def __init__(self, output_dir: str):
        self.root = Path(output_dir)

    def save_record(self, category_slug, card, record, previous_path=None):
        folder = self.root / category_slug
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{card.product_id}_{slugify(card.name)}.json"
        if previous_path:
            previous = Path(previous_path)
            if (previous.parent.resolve() == folder.resolve() and previous.suffix == ".json"
                    and previous.name.startswith(f"{card.product_id}_")):
                path = previous
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                json.dump(record, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            except BaseException:
                stream.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return str(path)

    def save(self, category_slug: str, product: Product, markdown: str) -> str:
        folder = self.root / category_slug
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{product.product_id}_{slugify(product.name)}.md"
        tmp = path.with_suffix(".md.tmp")
        tmp.write_text(markdown, encoding="utf-8")
        os.replace(tmp, path)
        return str(path)

    def write_index(self, category: Category, products: list[Product]) -> str:
        folder = self.root / category.slug
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "_index.csv"
        cols = ["listing_page", "product_id", "name", "listing_rating", "listing_review_count",
                "recommend_pct", "shortlist", "description", "url", "status", "file_path", "error"]
        field = {"listing_rating": "listing_rating", "listing_review_count": "listing_review_count"}
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for p in products:
                w.writerow([getattr(p, field.get(c, c)) if c != "status" else p.status.value for c in cols])
        return str(path)
