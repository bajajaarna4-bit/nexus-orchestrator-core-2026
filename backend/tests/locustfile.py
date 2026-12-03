from __future__ import annotations

from locust import HttpUser, between, task


class NexusOperatorUser(HttpUser):
    wait_time = between(0.5, 2.0)
    token: str = ""

    def on_start(self) -> None:
        res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@nexus.local", "password": "NexusAdmin2026!"},
        )
        if res.status_code == 200:
            self.token = res.json()["access_token"]

    @property
    def auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @task(3)
    def list_tools(self) -> None:
        self.client.get("/api/v1/tools", headers=self.auth_headers)

    @task(2)
    def list_runs(self) -> None:
        self.client.get("/api/v1/runs", headers=self.auth_headers)

    @task(1)
    def verify_audit(self) -> None:
        self.client.get("/api/v1/audit/verify", headers=self.auth_headers)
