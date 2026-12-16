"""Find a candidate only. Saving requires explicit user confirmation."""
import re
from urllib.parse import urlsplit

from ddgs import DDGS
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator


validate_https = URLValidator(schemes=["https"])
SKIP = {"g2", "capterra", "linkedin", "facebook", "wikipedia", "getapp", "softwareadvice", "justuseapp",
        "trustpilot", "youtube", "instagram", "reddit", "x", "twitter", "pinterest", "yelp"}


def contact_host(url):
    try:
        validate_https(url)
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if (len(url) > 2048 or parsed.username is not None or parsed.port not in (443, None)
                or "\\" in url or "." not in host or host.split(".")[-1].isdigit()
                or host.endswith((".local", ".internal", ".localhost"))
                or SKIP.intersection(host.split("."))):
            return None
        return host
    except (ValidationError, ValueError, TypeError):
        return None


def find_contact_page(product):
    results = DDGS(timeout=10).text(f'"{product}" contact us', max_results=10)
    brand = re.sub(r"\W", "", product.casefold())
    best, best_score = None, 0
    for result in results:
        url = result.get("href") or ""
        host = contact_host(url)
        if not host:
            continue
        path = urlsplit(url).path.casefold()
        title = (result.get("title") or "").casefold()
        if not re.search(r"contact|get-in-touch|talk-to-sales", path + " " + title):
            continue
        in_host = brand and any(brand in label.replace("-", "") for label in host.split(".")[:-1])
        in_title = brand and brand in re.sub(r"\W", "", title)
        in_path = brand and brand in re.sub(r"\W", "", path)
        if not (in_host or in_title or in_path):
            continue
        score = 4 * bool(in_host) + 2 * bool(in_title) + 2 * ("contact" in path) + bool(in_path)
        if score > best_score:
            best, best_score = url, score
    return best
