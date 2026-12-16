from __future__ import annotations

import re
import time
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from markdownify import markdownify

from ..domain.errors import ParseError
from ..domain.models import Product
from . import who_uses_markdown

WHO_USES_TITLE = re.compile(r"^Who uses\b", re.I)
SKIP_SECTIONS = re.compile(r"^User reviews$|^Top-rated software|trending topics|^Get Advice", re.I)
_DROP = ["script", "style", "noscript", "svg", "iframe", "img", "picture", "source",
         "video", "link", "button", "form", "input", "select", "textarea"]


def _preserve_product_details(soup: BeautifulSoup) -> None:
    for button in soup.select("section#features button[aria-expanded]"):
        description = button.parent.find_next_sibling("div")
        name = button.get_text(" ", strip=True)
        if description is None or not name or description.find("button"):
            continue
        detail = description.get_text(" ", strip=True)
        if detail:
            row = soup.new_tag("li")
            row.string = f"{name}: {detail}"
            wrapper = soup.new_tag("ul")
            wrapper.append(row)
            button.parent.replace_with(wrapper)
            description.decompose()

    for row in soup.select("section#support li"):
        yes = row.select_one("svg.lucide-check")
        no = row.select_one("svg.lucide-x")
        if bool(yes) != bool(no):
            row.insert(0, "[x] " if yes else "[ ] ")

    section = soup.select_one("section#integrations")
    if section is None:
        return
    grid = section.select_one(".flex-wrap.gap-3")
    if grid is None:
        return
    items = soup.new_tag("ul")
    for card in grid.find_all(recursive=False):
        label = card.find("span")
        if not label or not label.get_text(strip=True):
            continue
        item = soup.new_tag("li")
        name = label.get_text(" ", strip=True)
        link = card if card.name == "a" else card.find("a", href=True)
        if link and link.get("href"):
            anchor = soup.new_tag("a", href=link["href"])
            anchor.string = name
            item.append(anchor)
        else:
            item.string = name
        items.append(item)
    if items.contents:
        grid.replace_with(items)
    expected = section.get("data-reported-integrations")
    if not expected:
        toggle = section.find("button", string=re.compile(r"See all [\d,]+ integrations", re.I))
        if toggle:
            expected = re.search(r"[\d,]+", toggle.get_text()).group().replace(",", "")
    if expected and str(expected).isdigit():
        count = soup.new_tag("p")
        count.string = f"Reported integrations: {expected}"
        section.append(count)


class ProductMarkdownRenderer:
    """Whole product page -> markdown. Works on the raw HTML, so text hidden behind
    'show more' / accordions (present in the markup) is included."""

    def render(self, html: str, product: Product, category_url: str, base_url: str,
               who_uses: dict | None = None) -> str:
        soup = BeautifulSoup(html, "lxml")
        _preserve_product_details(soup)
        for t in soup(_DROP):
            t.decompose()
        for a in soup.find_all("a", href=True):
            a["href"] = urljoin(base_url, a["href"])

        md = markdownify(str(soup.body or soup), heading_style="ATX", bullets="-")
        md = re.sub(r"[ \t]+\n", "\n", md)
        md = re.sub(r"\n{3,}", "\n\n", md)

        sections = []
        for part in re.split(r"(?m)^## ", md)[1:]:          # [0] is nav/header noise
            title = part.split("\n", 1)[0].strip()
            if not SKIP_SECTIONS.search(title):
                sections.append("## " + part.rstrip())
        if not sections:
            raise ParseError(f"no sections found on {product.url}")

        chart_warnings: list[str] = []
        if who_uses is not None:                 # None = extraction was not attempted: keep the page's own text
            sections_data, chart_warnings = who_uses_markdown.clean(who_uses)
            tables = who_uses_markdown.render(sections_data)
            idx = next((i for i, sec in enumerate(sections)
                        if WHO_USES_TITLE.search(sec[3:].split("\n", 1)[0].strip())), None)
            if tables:
                if idx is not None:
                    title_line, _, body = sections[idx].partition("\n")
                    intro = next((l.strip() for l in body.splitlines() if l.strip().lower().startswith("based on")), "")
                    sections[idx] = title_line + "\n\n" + (f"_{intro}_\n\n" if intro else "") + tables
                else:
                    sections.append(f"## Who uses {product.name}?\n\n" + tables)
            elif idx is not None:                # nothing trustworthy to show: drop the page's empty widget text
                sections.pop(idx)

        q = lambda v: '"' + str(v).replace('"', '\\"') + '"'
        front = "\n".join([
            "---",
            f"product_id: {product.product_id}",
            f"name: {q(product.name)}",
            f"url: {product.url}",
            f"listing_page: {product.listing_page}",
            f"listing_rating: {q(product.listing_rating)}",
            f"listing_review_count: {q(product.listing_review_count)}",
            f"recommend_pct: {q(product.recommend_pct)}",
            f"capterra_shortlist: {q(product.shortlist)}",
            f"source_category_page: {category_url}",
            *([f"chart_warnings: {q('; '.join(chart_warnings))}"] if chart_warnings else []),
            f"scraped_at: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
            "---", ""])
        head = f"# {product.name}\n\n"
        if product.description:
            head += f"> {product.description}\n\n"
        return front + head + "\n\n".join(sections) + "\n"
