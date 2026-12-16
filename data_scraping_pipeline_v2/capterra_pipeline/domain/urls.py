from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


def slug_from_url(url: str) -> str:
    path = urlparse(url).path.strip("/")
    return re.sub(r"[^a-z0-9]+", "_", path.lower()).strip("_") or "root"


def slugify(text: str, n: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n] or "item"


def with_page(url: str, page: int) -> str:
    u = urlparse(url)
    q = dict(parse_qsl(u.query))
    q["page"] = str(page)
    return urlunparse(u._replace(query=urlencode(q)))


def base_of(url: str) -> str:
    u = urlparse(url)
    return f"{u.scheme}://{u.netloc}"
