from typing import Callable

import httpx

from app.config import settings


class OllamaUnavailableError(Exception):
    """Raised when Ollama cannot be reached or returns an error after retry."""


class OllamaClient:
    """Non-streaming client for Ollama /api/generate."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        num_ctx: int | None = None,
        num_predict: int | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.num_ctx = num_ctx if num_ctx is not None else settings.OLLAMA_NUM_CTX
        self.num_predict = num_predict if num_predict is not None else settings.OLLAMA_NUM_PREDICT
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.OLLAMA_TIMEOUT_SECONDS
        )

    def generate(self, prompt: str) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
            },
        }
        last_exc: Exception | None = None
        for _ in range(2):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(url, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    return str(data.get("response", "")).strip()
            except (httpx.HTTPError, ValueError) as exc:
                last_exc = exc
        raise OllamaUnavailableError(f"Ollama request failed: {last_exc}")


class FakeLLM:
    """Deterministic fake LLM client for tests."""

    def __init__(self, responses: list[str | Exception] | Callable[[str], str]) -> None:
        self._responses = responses
        self._index = 0
        self.calls: list[str] = []

    def generate(self, prompt: str) -> str:
        self.calls.append(prompt)
        if callable(self._responses):
            return self._responses(prompt)
        if self._index >= len(self._responses):
            raise OllamaUnavailableError("No more fake responses")
        item = self._responses[self._index]
        self._index += 1
        if isinstance(item, Exception):
            raise item
        return item
