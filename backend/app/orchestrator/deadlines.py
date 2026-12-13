"""Hard wall-clock deadlines for batch runs and adapter stages."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


class DeadlineExceeded(Exception):
    """Raised when a batch or stage deadline has passed."""


@dataclass(frozen=True)
class Deadline:
    """Immutable deadline anchored to UTC."""

    ends_at: datetime
    label: str = "batch"

    @classmethod
    def from_minutes(cls, minutes: float, *, label: str = "batch") -> Deadline:
        return cls(
            ends_at=datetime.now(timezone.utc) + timedelta(minutes=minutes),
            label=label,
        )

    @classmethod
    def from_seconds(cls, seconds: float, *, label: str = "stage") -> Deadline:
        return cls(
            ends_at=datetime.now(timezone.utc) + timedelta(seconds=seconds),
            label=label,
        )

    def remaining_seconds(self, now: datetime | None = None) -> float:
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        return (self.ends_at - current).total_seconds()

    def expired(self, now: datetime | None = None) -> bool:
        return self.remaining_seconds(now) <= 0

    def check(self, now: datetime | None = None) -> None:
        if self.expired(now):
            raise DeadlineExceeded(
                f"{self.label} deadline exceeded at {self.ends_at.isoformat()}"
            )

    def child(self, seconds: float, *, label: str) -> Deadline:
        """Return a tighter deadline that never exceeds this one."""
        parent_end = self.ends_at
        proposed = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        return Deadline(ends_at=min(parent_end, proposed), label=label)
