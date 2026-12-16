"""Read-only baseline against a local Compose stack. No provider calls."""
from urllib.parse import urlparse

from locust import HttpUser, between, task


class Visitor(HttpUser):
    host = "http://127.0.0.1:8080"
    wait_time = between(0.5, 1.5)

    def on_start(self):
        if urlparse(self.host).hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("Run against a local instance only")

    @task
    def session(self):
        with self.client.get("/api/auth/session/", catch_response=True) as response:
            if response.status_code != 200 or '"csrf"' not in response.text:
                response.failure("Session bootstrap unavailable")

    @task
    def landing(self):
        with self.client.get("/", catch_response=True) as response:
            if response.status_code != 200 or 'id="root"' not in response.text:
                response.failure("Expected the React app shell")
