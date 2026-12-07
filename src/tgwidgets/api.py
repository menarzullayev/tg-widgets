"""Minimal Bot API client on the standard library.

Bot API 10.4 (2026-11-09) added widgets; client libraries do not know the new
methods yet, so this calls the HTTP API directly.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class ApiError(Exception):
    def __init__(self, method: str, code: int, description: str):
        super().__init__(f"{method}: {code} {description}")
        self.method = method
        self.code = code
        self.description = description

    @property
    def not_modified(self) -> bool:
        # An edit that changes nothing; the docs say to treat it as done.
        return "message is not modified" in self.description


class BotApi:
    def __init__(self, token: str, base: str = "https://api.telegram.org", timeout: float = 70):
        self._url = f"{base}/bot{token}/"
        self._timeout = timeout

    def call(self, method: str, **params: Any) -> Any:
        body = json.dumps({k: v for k, v in params.items() if v is not None}).encode()
        req = urllib.request.Request(
            self._url + method, data=body, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                payload: dict[str, Any] = json.load(resp)
        except urllib.error.HTTPError as e:
            payload = json.load(e)
        if not payload.get("ok"):
            raise ApiError(method, payload.get("error_code", 0), payload.get("description", ""))
        return payload["result"]
