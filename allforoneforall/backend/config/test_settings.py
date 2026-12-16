"""Workspace/API tests use PostgreSQL without the scraper's external products table."""
from .settings import *  # noqa: F403


class SkipExternalCatalog:
    def allow_migrate(self, db, app_label, **kwargs):
        if app_label in {"app_catalog", "app_contacts"}:
            return False
        return None


DATABASE_ROUTERS = ["config.test_settings.SkipExternalCatalog"]

