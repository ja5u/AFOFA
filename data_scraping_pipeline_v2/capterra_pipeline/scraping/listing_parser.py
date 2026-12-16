from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..domain.models import ProductCard

PROD_RE = re.compile(r"/p/(\d+)/([^/?#]+)")
_STOP_TAGS = {"body", "html", "main", "[document]"}


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


@dataclass(frozen=True)
class ListingPage:
    cards: list[ProductCard]
    total_pages: int | None


class ListingParser:
    """Category listing HTML -> product cards (+ total page count when advertised)."""

    def parse(self, html: str, base_url: str, page: int, *, confirmed_total_only=False) -> ListingPage:
        soup = BeautifulSoup(html, "lxml")
        return ListingPage(self._cards(soup, base_url, page), self._total_pages(soup, confirmed_total_only))

    # ---------------------------------------------------------------- pages
    @staticmethod
    def _total_pages(soup, confirmed_total_only=False) -> int | None:
        m = re.search(r"Page\s+\d+\s+of\s+(\d+)", soup.get_text(" "), re.I)
        if m:
            return int(m.group(1))
        if confirmed_total_only:
            for a in soup.select('a[rel~="last"], a[aria-label*="last page" i]'):
                last = re.search(r"[?&]page=(\d+)", a.get("href", ""))
                if last:
                    return int(last[1])
            return None
        nums = [int(n) for a in soup.find_all("a", href=True)
                for n in re.findall(r"[?&]page=(\d+)", a["href"])]
        return max(nums) if nums else None

    # ---------------------------------------------------------------- cards
    @staticmethod
    def _ids(el) -> set[str]:
        return {m.group(1) for a in el.find_all("a", href=True) if (m := PROD_RE.search(a["href"]))}

    def _cards(self, soup, base_url: str, page: int) -> list[ProductCard]:
        cards, seen = [], set()
        for a in soup.find_all("a", href=True):
            m = PROD_RE.search(a["href"])
            if not m or m.group(1) in seen:
                continue
            pid, slug = m.groups()
            seen.add(pid)

            card = a
            while (card.parent is not None and card.parent.name not in _STOP_TAGS
                   and len(self._ids(card.parent)) <= 1):
                card = card.parent

            text = card.get_text("\n", strip=True)
            lines = [clean(x) for x in text.split("\n") if clean(x)]
            mine = [x for x in card.find_all("a", href=True) if f"/p/{pid}/" in x["href"]]

            learn = next((x for x in mine
                          if re.match(r"^Learn more about ", clean(x.get_text()), re.I)), None)
            name = re.sub(r"^Learn more about\s+", "", clean(learn.get_text()), flags=re.I) if learn else ""
            if not name:
                h = card.find(["h1", "h2", "h3", "h4"])
                name = clean(h.get_text()) if h else ""
            if not name:
                cands = [clean(x.get_text()) for x in mine
                         if clean(x.get_text())
                         and not re.match(r"^\d(\.\d)?\s*\(", clean(x.get_text()))
                         and not re.search(r"learn more|visit|reviews?|website|compare|shortlist|pricing",
                                           x.get_text(), re.I)]
                name = max(cands, key=len) if cands else slug.replace("-", " ")

            rating = count = ""
            rm = re.search(r"(\d(?:\.\d)?)\s*\(\s*([\d,]+)\s*\)", text)
            if rm:
                rating, count = rm.group(1), rm.group(2).replace(",", "")

            desc = ""
            if learn:
                box = learn.find_parent("p") or learn.parent
                desc = clean(box.get_text()).replace(clean(learn.get_text()), "").strip()
            if not desc:
                longish = [l for l in lines if 50 < len(l) < 500]
                desc = max(longish, key=len) if longish else ""

            rec = re.search(r"(\d+)%\s*recommend", text, re.I)
            cards.append(ProductCard(
                product_id=pid, slug=slug, name=name, url=urljoin(base_url, f"/p/{pid}/{slug}/"),
                listing_page=page, rating=rating, review_count=count,
                recommend_pct=rec.group(1) if rec else "",
                shortlist="yes" if re.search(r"Capterra Shortlist", text, re.I) else "",
                description=desc))
        return cards
