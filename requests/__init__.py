from __future__ import annotations

from typing import Any, Dict, Optional


class RequestException(Exception):
    """Base exception mirroring the real requests.RequestException."""


class HTTPError(RequestException):
    """HTTP-specific exception carrying the response payload."""

    def __init__(self, message: str, *, response: Optional[Any] = None):
        super().__init__(message)
        self.response = response


class Session:
    """Very small stub compatible with the usage in the test suite."""

    def __init__(self) -> None:
        self.adapters: Dict[str, Any] = {}

    def mount(self, prefix: str, adapter: Any) -> None:
        self.adapters[prefix] = adapter

    def request(
        self,
        method: str,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None,
        json: Optional[Dict[str, Any]] = None,
    ) -> Any:
        raise RequestException("HTTP requests are not supported in the test environment.")


__all__ = ["HTTPError", "RequestException", "Session"]
