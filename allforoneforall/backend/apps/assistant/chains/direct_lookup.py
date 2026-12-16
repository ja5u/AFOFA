"""Fast path for unambiguous field lookups. All other questions use the model planner."""
import re

from .product_question import Condition, QuestionPlan
from apps.assistant.retrievers.question_facts import normal


def is_scope_count(question):
    """Only bare totals. Qualifiers such as 'with a trial' need retrieval."""
    return bool(re.fullmatch(
        r"(?:please )?(?:how many|count(?: the)?|(?:what is the )?(?:total )?number of|total)"
        r" (?:products?|tools?|apps?|applications?)"
        r"(?: (?:do we have|we have|are there|are available|are shown|are listed|are|do i have))?"
        r"(?: (?:here|in total|(?:in|on) (?:this|the|my|current) (?:graph|page|results|selection)))?",
        normal(question),
    ))


def direct_plan(question, products):
    text = " " + normal(question) + " "
    named = []
    for p in sorted(products, key=lambda p: -len(p["name"])):
        name = normal(p["name"])
        if name and f" {name} " in text:
            named.append(p["name"])
            text = text.replace(f" {name} ", " ")
    scope = "named" if named else "previous" if set(text.split()) & {"those", "them", "their", "it"} else "current"
    terms = {"free_version": r"free (?:versions?|plans?|tiers?)", "free_trial": r"(?:free )?trials?",
             "price": r"(?:starting )?prices?|pricing|costs?"}
    fields = [(key, "") for key, pattern in terms.items() if re.search(r"\b" + pattern + r"\b", text)]
    rest = re.sub(r"\b(?:" + "|".join(terms.values()) + r")\b", "", text)
    # Use option labels actually present on the current graph.
    options = {(section, item["label"]) for p in products
               for section in ("support", "training", "deployment")
               for item in (p["details"].get("support_and_training") or {}).get(section) or []
               if isinstance(item, dict) and item.get("label")}
    if re.search(r"\bintegrat(?:ion|ions|e|es)\b", rest):
        options.update(("integration", item["name"]) for p in products
                       for item in p["details"].get("integrations") or []
                       if isinstance(item, dict) and item.get("name"))
    for key, option in sorted(options, key=lambda pair: -len(pair[1])):
        label = normal(option)
        if label and f" {label} " in rest:
            fields.append((key, option))
            rest = rest.replace(f" {label} ", " ")
    if any(field == "integration" for field, _ in fields):
        rest = re.sub(r"\b(?:as|integrations?|integrates?)\b", "", rest)
    allowed = set(("which what how many list listed show me of these those them it their tools products "
                   "apps software ones have has does do don doesn t a an any offer offers with without or "
                   "and neither nor no not both compare whether is are for the provide provides").split())
    if not fields or set(rest.split()) - allowed:
        return None
    negative = bool(re.search(r"\b(neither|not|no|without|don t|doesn t)\b", text))
    if len(fields) > 1 and negative and not ("neither" in text or " or " in text or " and no " in text):
        return None
    if named or ("price", "") in fields:
        action = "answer"
    else:
        action = "count" if "how many" in text else "list"
    return QuestionPlan(scope=scope, names=named, action=action,
        combine="any" if " or " in text and not negative else "all",
        conditions=[Condition(field=f, operator="no" if negative else "yes", value=value) for f, value in fields])

