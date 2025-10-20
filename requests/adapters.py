from __future__ import annotations


class HTTPAdapter:
    """Lightweight stub for requests.adapters.HTTPAdapter."""

    def __init__(self, max_retries=None) -> None:  # pragma: no cover - trivial
        self.max_retries = max_retries


__all__ = ["HTTPAdapter"]
