"""A thin client for the service, for scripts and for the Vercel
dashboard to read the leaderboard with. No secret is ever printed:
the model key is sent once in the submit call and never logged."""

from __future__ import annotations

import time

import httpx


class ServiceClient:
    """Small wrapper over the public and run APIs."""

    def __init__(self, base_url: str, api_key: str | None = None,
                 timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        # trust_env=False: the client talks directly to the service,
        # and this VM's NO_PROXY carries bracketed IPv6 entries that
        # break httpx proxy parsing (the same quirk evalscore strips
        # in its config).
        self.client = httpx.Client(
            base_url=self.base_url, timeout=timeout, trust_env=False
        )

    def _headers(self) -> dict:
        if self.api_key:
            return {"X-Api-Key": self.api_key}
        return {}

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def health(self) -> dict:
        reply = self.client.get("/health")
        reply.raise_for_status()
        return reply.json()

    def suites(self) -> dict:
        reply = self.client.get("/suites")
        reply.raise_for_status()
        return reply.json()

    def leaderboard(self) -> list[dict]:
        reply = self.client.get("/leaderboard")
        reply.raise_for_status()
        return reply.json()["leaderboard"]

    def submit_run(self, model: str, provider: str, model_api_key: str,
                   suites: list[str] | None = None,
                   task_ids: list[str] | None = None,
                   name: str | None = None, config: str = "baseline",
                   judge: bool = True,
                   judge_model: str | None = None,
                   base_url: str | None = None,
                   public: bool = False,
                   idempotency_key: str | None = None) -> dict:
        """Submit an evaluation. Returns the run id and queue place."""
        body = {
            "model": model,
            "provider": provider,
            "model_api_key": model_api_key,
            "config": config,
            "judge": judge,
            "public": public,
        }
        if suites is not None:
            body["suites"] = suites
        if task_ids is not None:
            body["task_ids"] = task_ids
        if name is not None:
            body["name"] = name
        if judge_model is not None:
            body["judge_model"] = judge_model
        if base_url is not None:
            body["base_url"] = base_url
        headers = self._headers()
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        reply = self.client.post("/runs", json=body, headers=headers)
        reply.raise_for_status()
        return reply.json()

    def run_status(self, run_id: str) -> dict:
        reply = self.client.get(f"/runs/{run_id}/status", headers=self._headers())
        reply.raise_for_status()
        return reply.json()

    def run_detail(self, run_id: str) -> dict:
        reply = self.client.get(f"/runs/{run_id}", headers=self._headers())
        reply.raise_for_status()
        return reply.json()

    def wait_for_run(self, run_id: str, poll_seconds: float = 5.0,
                     timeout: float = 3600.0) -> dict:
        """Poll a run until it finishes, fails, or is interrupted.
        Returns the final status dict."""
        deadline = time.time() + timeout
        while True:
            status = self.run_status(run_id)
            if status["status"] in ("finished", "failed", "interrupted"):
                return status
            if time.time() > deadline:
                raise TimeoutError(
                    f"run {run_id} did not finish in {timeout} seconds"
                )
            time.sleep(poll_seconds)

    def cancel_run(self, run_id: str) -> dict:
        reply = self.client.post(
            f"/runs/{run_id}/cancel", headers=self._headers()
        )
        reply.raise_for_status()
        return reply.json()

    def next_review_item(self, run_id: str, reviewer: str) -> dict:
        reply = self.client.get(
            f"/runs/{run_id}/review/next",
            params={"reviewer": reviewer},
            headers=self._headers(),
        )
        reply.raise_for_status()
        return reply.json()

    def submit_review(self, run_id: str, reviewer: str, task_id: str,
                      human_score: float, note: str = "") -> dict:
        reply = self.client.post(
            f"/runs/{run_id}/reviews",
            json={
                "reviewer": reviewer,
                "task_id": task_id,
                "human_score": human_score,
                "note": note,
            },
            headers=self._headers(),
        )
        reply.raise_for_status()
        return reply.json()

    def calibration(self) -> dict:
        """Judge calibration across public runs. No key needed."""
        reply = self.client.get("/calibration")
        reply.raise_for_status()
        return reply.json()

    def run_calibration(self, run_id: str) -> dict:
        """Judge calibration for one readable run."""
        reply = self.client.get(
            f"/runs/{run_id}/calibration", headers=self._headers()
        )
        reply.raise_for_status()
        return reply.json()
