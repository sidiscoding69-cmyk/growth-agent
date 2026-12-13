"""Deterministic batch stage machine.

Stages match the 30-minute budget in the implementation plan.
Transitions are explicit; specialists never decide the next stage.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class Stage(str, Enum):
    BOOTSTRAP = "bootstrap"
    DISCOVERY = "discovery"
    NORMALIZE = "normalize"
    CONTEXT = "context"
    LOCAL_AI = "local_ai"
    CLOUD_QUALITY = "cloud_quality"
    PERSIST = "persist"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


# Ordered happy-path stages (excludes terminal FAILED/SKIPPED)
PIPELINE: tuple[Stage, ...] = (
    Stage.BOOTSTRAP,
    Stage.DISCOVERY,
    Stage.NORMALIZE,
    Stage.CONTEXT,
    Stage.LOCAL_AI,
    Stage.CLOUD_QUALITY,
    Stage.PERSIST,
    Stage.DONE,
)

# Soft per-stage budgets in minutes (sum ≈ 30). Persist is reserved last.
STAGE_BUDGET_MINUTES: dict[Stage, float] = {
    Stage.BOOTSTRAP: 2.0,
    Stage.DISCOVERY: 9.0,
    Stage.NORMALIZE: 3.0,
    Stage.CONTEXT: 4.0,
    Stage.LOCAL_AI: 5.0,
    Stage.CLOUD_QUALITY: 4.0,
    Stage.PERSIST: 3.0,
}


@dataclass
class StageRecord:
    stage: Stage
    status: str = "pending"  # pending|running|completed|skipped|failed|pending_ai
    started_at: str | None = None
    ended_at: str | None = None
    duration_ms: int | None = None
    notes: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage.value,
            "status": self.status,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_ms": self.duration_ms,
            "notes": list(self.notes),
            "details": dict(self.details),
        }


@dataclass
class BatchState:
    run_id: str
    batch_name: str
    dry_run: bool
    current: Stage = Stage.BOOTSTRAP
    records: dict[str, StageRecord] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        for stage in PIPELINE:
            self.records.setdefault(stage.value, StageRecord(stage=stage))

    def begin(self, stage: Stage) -> None:
        if stage not in {Stage.FAILED, Stage.SKIPPED} and stage != self.current:
            # Allow advancing only along the pipeline or to terminal states
            if stage in PIPELINE:
                idx = PIPELINE.index(stage)
                cur_idx = PIPELINE.index(self.current) if self.current in PIPELINE else -1
                if idx < cur_idx:
                    raise ValueError(f"Cannot move backwards from {self.current} to {stage}")
        self.current = stage
        record = self.records.setdefault(stage.value, StageRecord(stage=stage))
        record.status = "running"
        record.started_at = datetime.now(timezone.utc).isoformat()

    def complete(self, stage: Stage, *, notes: list[str] | None = None, **details: Any) -> None:
        record = self.records[stage.value]
        record.status = "completed"
        record.ended_at = datetime.now(timezone.utc).isoformat()
        if record.started_at:
            start = datetime.fromisoformat(record.started_at)
            end = datetime.fromisoformat(record.ended_at)
            record.duration_ms = int((end - start).total_seconds() * 1000)
        if notes:
            record.notes.extend(notes)
        record.details.update(details)

    def skip(self, stage: Stage, reason: str) -> None:
        record = self.records[stage.value]
        record.status = "skipped"
        record.notes.append(reason)
        record.ended_at = datetime.now(timezone.utc).isoformat()

    def mark_pending(self, stage: Stage, reason: str) -> None:
        record = self.records[stage.value]
        record.status = "pending_ai"
        record.notes.append(reason)
        record.ended_at = datetime.now(timezone.utc).isoformat()
        self.warnings.append(reason)

    def fail(self, stage: Stage, error: str) -> None:
        record = self.records[stage.value]
        record.status = "failed"
        record.notes.append(error)
        record.ended_at = datetime.now(timezone.utc).isoformat()
        self.errors.append(error)
        self.current = Stage.FAILED

    def advance(self) -> Stage | None:
        if self.current in {Stage.DONE, Stage.FAILED, Stage.SKIPPED}:
            return None
        if self.current not in PIPELINE:
            return None
        idx = PIPELINE.index(self.current)
        if idx + 1 >= len(PIPELINE):
            return None
        nxt = PIPELINE[idx + 1]
        self.current = nxt
        return nxt

    def timings_dict(self) -> dict[str, Any]:
        return {k: v.to_dict() for k, v in self.records.items()}
