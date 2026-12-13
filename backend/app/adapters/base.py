"""Adapter interface contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AdapterResult:
    adapter_name: str
    status: str  # ok | partial | blocked | needs_setup | error | dry_run
    items: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    artifact_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseAdapter(ABC):
    name: str

    @abstractmethod
    def discover(self, *, dry_run: bool = True, deadline_seconds: float | None = None) -> AdapterResult:
        raise NotImplementedError

    def prompt_capabilities(self) -> dict[str, Any]:
        """Report which prompt controls this upstream tool actually supports."""
        return {"configurable_system_prompt": False, "notes": "Not yet integrated"}
