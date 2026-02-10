from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


FALLBACK_TEXT = "Explanation not available offline."


@dataclass(frozen=True)
class OllamaConfig:
    enabled: bool = False
    base_url: str = "http://localhost:11434"
    model: str = "llama2"
    timeout_seconds: float = 2.0


class OllamaAssist:
    """
    Optional local-only explanation assistant.
    Advisory narrative support only; no system state changes.
    """

    def __init__(self, config: OllamaConfig | None = None) -> None:
        self._config = config or OllamaConfig()
        self._logger = logging.getLogger("open-robot-autonomy.ollama_assist")

    def is_available(self) -> bool:
        if not self._config.enabled:
            return False
        try:
            _ = self._get_json(f"{self._config.base_url}/api/tags")
            return True
        except Exception:
            return False

    def generate_explanation(self, prompt: str) -> str:
        if not self._config.enabled:
            return FALLBACK_TEXT
        try:
            payload = {
                "model": self._config.model,
                "prompt": prompt,
                "stream": False,
            }
            data = self._post_json(f"{self._config.base_url}/api/generate", payload)
            text = str(data.get("response", "")).strip()
            return text if text else FALLBACK_TEXT
        except Exception:
            return FALLBACK_TEXT

    def _get_json(self, url: str) -> dict[str, Any]:
        req = Request(url, method="GET")
        with urlopen(req, timeout=self._config.timeout_seconds) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        with urlopen(req, timeout=self._config.timeout_seconds) as resp:
            return json.loads(resp.read().decode("utf-8"))
