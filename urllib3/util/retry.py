from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Set


@dataclass
class Retry:
    """Minimal Retry stub matching the constructor signature used in tests."""

    total: int = 0
    status: Optional[int] = None
    backoff_factor: float = 0.0
    status_forcelist: Optional[Iterable[int]] = None
    allowed_methods: Optional[Set[str]] = None
    raise_on_status: bool = True

    def new(self, **changes):  # pragma: no cover - unused but keeps parity
        data = self.__dict__.copy()
        data.update(changes)
        return Retry(**data)


__all__ = ["Retry"]
