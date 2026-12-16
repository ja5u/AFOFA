"""
Chart data (from who_uses.js) -> markdown tables that live INSIDE the product's .md file.

Nothing is stored separately. Values that cannot be trusted are dropped and reported in the
file's front matter (`chart_warnings`) instead of being written silently:
  * company size must add up to ~100%  (the check that would have caught 72 / 86 / 86)
  * a legend cannot add up to much more than 100%
"""
from __future__ import annotations

SECTIONS = (("company_size", "Company size"),
            ("top_job_functions", "Top job functions"),
            ("top_industries", "Top industries"))
SUM_TOLERANCE = 3


def _fmt(v) -> str:
    return f"{v:g}%"


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def clean(data: dict) -> tuple[list[dict], list[str]]:
    """-> ([{title, reviews, rows, note}], warnings). Untrustworthy sections get no rows."""
    warnings = list(data.get("warnings") or [])
    sections = []
    for key, title in SECTIONS:
        sec = data.get(key) or {}
        note = ""
        if key == "company_size":
            vals = sec.get("values_percent") or {}
            rows = [(k, v) for k, v in vals.items()]
            total = sum(v for _, v in rows)
            if rows and abs(total - 100) > SUM_TOLERANCE:
                warnings.append(f"{title}: values add up to {total:g}%, so they were not saved")
                rows = []
            if rows and "bar height" in (sec.get("source") or ""):
                note = "Measured from the chart's bar heights (the chart shows no numbers); accurate to about 1 point."
        else:
            rows = [(i["label"], i["percent"]) for i in (sec.get("items") or [])]
            total = sum(v for _, v in rows)
            if total > 100 + SUM_TOLERANCE:
                warnings.append(f"{title}: values add up to {total:g}%, so they were not saved")
                rows = []
        sections.append({"title": title, "reviews": sec.get("reviews"), "rows": rows, "note": note})
    seen, uniq = set(), []
    for w in warnings:                          # keep order, drop duplicates (JS and Python both check sums)
        if w not in seen:
            seen.add(w)
            uniq.append(w)
    return sections, uniq


def render(sections: list[dict]) -> str:
    """Markdown for the sections that have data ('' if none)."""
    out = []
    for s in sections:
        if not s["rows"]:
            continue
        head = f"### {s['title']}" + (f" (based on {s['reviews']:,} reviews)" if s["reviews"] else "")
        table = ["| Label | Value |", "|---|---|"] + [f"| {_cell(k)} | {_fmt(v)} |" for k, v in s["rows"]]
        out.append(head + "\n\n" + "\n".join(table) + (f"\n\n_{s['note']}_" if s["note"] else ""))
    return "\n\n".join(out)
