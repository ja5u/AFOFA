"""Validated data contracts returned by the language model."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


FILTER_FIELDS = {
    "identity.name": "product name",
    "features.catalog_entries": "feature names and descriptions",
    "integrations": "integration names",
    "pricing.free_trial": "free-trial availability",
    "pricing.free_version": "free-version availability",
    "pricing.starting_price.amount": "starting price amount",
    "support_and_training.support": "support options and availability",
    "support_and_training.training": "training options and availability",
    "support_and_training.deployment": "deployment options and availability",
    "support_and_training.typical_users": "listed user types",
    "who_uses.company_size.values_percent": "review-profile company-size percentages; valid labels: Small business, Midsize businesses, Enterprise",
    "who_uses.top_industries.items": "review-profile industries",
    "who_uses.top_job_functions.items": "review-profile job functions",
}

FilterField = Literal[
    "identity.name",
    "features.catalog_entries",
    "integrations",
    "pricing.free_trial",
    "pricing.free_version",
    "pricing.starting_price.amount",
    "support_and_training.support",
    "support_and_training.training",
    "support_and_training.deployment",
    "support_and_training.typical_users",
    "who_uses.company_size.values_percent",
    "who_uses.top_industries.items",
    "who_uses.top_job_functions.items",
]
FilterOperator = Literal["semantic_match", "contains", "equals", "lte", "gte", "available", "unavailable", "preference"]


class SearchCondition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: FilterField
    operator: FilterOperator
    value: str = Field(min_length=1, max_length=240)
    label: str = Field(default="", max_length=240)


class SearchInterpretation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    corrected_query: str = Field(min_length=1, max_length=1000)
    categories: list[str] = Field(default_factory=list, max_length=5)
    conditions: list[SearchCondition] = Field(default_factory=list, max_length=12)


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str
    product_name: str
    field: str
    evidence: str = Field(min_length=1, max_length=600)


class ProductAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=4000)
    citations: list[Citation] = Field(default_factory=list, max_length=400)
    not_in_catalog: bool = False
