"""Shared cloud inference budget manager.

Every OpenRouter / Gemini call (central quality pass and Jev fallback) MUST
go through ModelBudgetManager. Local Ollama calls are free and unmetered here.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.schema import CloudQualityConfig
from app.db.models import CloudSpendLedger, ModelCall, utcnow


class BudgetExhausted(Exception):
    """Raised before a cloud request when a hard cap would be exceeded."""

    def __init__(self, message: str, *, period: str, remaining: float) -> None:
        super().__init__(message)
        self.period = period
        self.remaining = remaining


@dataclass(frozen=True)
class CostEstimate:
    input_tokens: int
    output_tokens: int
    estimated_usd: float
    input_usd_per_million: float
    output_usd_per_million: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "estimated_usd": self.estimated_usd,
            "input_usd_per_million": self.input_usd_per_million,
            "output_usd_per_million": self.output_usd_per_million,
        }


@dataclass
class BudgetReservation:
    id: str
    run_id: str
    estimated_usd: float
    purpose: str
    status: str = "reserved"  # reserved|committed|released


@dataclass
class BudgetSnapshot:
    run_spent: float
    run_reserved: float
    run_cap: float
    day_spent: float
    day_cap: float
    month_spent: float
    month_cap: float

    @property
    def run_remaining(self) -> float:
        return max(0.0, self.run_cap - self.run_spent - self.run_reserved)

    @property
    def day_remaining(self) -> float:
        return max(0.0, self.day_cap - self.day_spent)

    @property
    def month_remaining(self) -> float:
        return max(0.0, self.month_cap - self.month_spent)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_spent": round(self.run_spent, 6),
            "run_reserved": round(self.run_reserved, 6),
            "run_cap": self.run_cap,
            "run_remaining": round(self.run_remaining, 6),
            "day_spent": round(self.day_spent, 6),
            "day_cap": self.day_cap,
            "day_remaining": round(self.day_remaining, 6),
            "month_spent": round(self.month_spent, 6),
            "month_cap": self.month_cap,
            "month_remaining": round(self.month_remaining, 6),
        }


def estimate_cost(
    *,
    input_tokens: int,
    output_tokens: int,
    input_usd_per_million: float,
    output_usd_per_million: float,
) -> CostEstimate:
    estimated = (input_tokens / 1_000_000) * input_usd_per_million + (
        output_tokens / 1_000_000
    ) * output_usd_per_million
    # Round up to 6 decimal places so we never under-reserve.
    estimated = math.ceil(estimated * 1_000_000) / 1_000_000
    return CostEstimate(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_usd=estimated,
        input_usd_per_million=input_usd_per_million,
        output_usd_per_million=output_usd_per_million,
    )


class ModelBudgetManager:
    """Serialize cloud spend against per-run / day / month hard caps."""

    def __init__(
        self,
        session: Session,
        config: CloudQualityConfig,
        *,
        run_id: str,
        timezone_name: str = "Asia/Kolkata",
    ) -> None:
        self.session = session
        self.config = config
        self.run_id = run_id
        self.tz = ZoneInfo(timezone_name)
        self._open_reservations: dict[str, BudgetReservation] = {}

    def _period_keys(self, when: datetime | None = None) -> tuple[str, str, str]:
        now = when or datetime.now(self.tz)
        if now.tzinfo is None:
            now = now.replace(tzinfo=self.tz)
        else:
            now = now.astimezone(self.tz)
        day_key = now.strftime("%Y-%m-%d")
        month_key = now.strftime("%Y-%m")
        return self.run_id, day_key, month_key

    def _get_or_create_ledger(self, period_type: str, period_key: str) -> CloudSpendLedger:
        stmt = select(CloudSpendLedger).where(
            CloudSpendLedger.period_type == period_type,
            CloudSpendLedger.period_key == period_key,
        )
        row = self.session.execute(stmt).scalar_one_or_none()
        if row is None:
            row = CloudSpendLedger(
                id=str(uuid.uuid4()),
                period_type=period_type,
                period_key=period_key,
                reserved_usd=0.0,
                actual_usd=0.0,
                call_count=0,
            )
            self.session.add(row)
            self.session.flush()
        return row

    def snapshot(self) -> BudgetSnapshot:
        run_key, day_key, month_key = self._period_keys()
        run_row = self._get_or_create_ledger("run", run_key)
        day_row = self._get_or_create_ledger("day", day_key)
        month_row = self._get_or_create_ledger("month", month_key)
        return BudgetSnapshot(
            run_spent=run_row.actual_usd,
            run_reserved=run_row.reserved_usd,
            run_cap=self.config.max_spend_usd_per_run,
            day_spent=day_row.actual_usd,
            day_cap=self.config.max_spend_usd_per_day,
            month_spent=month_row.actual_usd,
            month_cap=self.config.max_spend_usd_per_month,
        )

    def estimate_for_quality_item(self) -> CostEstimate:
        return estimate_cost(
            input_tokens=self.config.max_input_tokens_per_item,
            output_tokens=self.config.max_output_tokens_per_item,
            input_usd_per_million=self.config.input_usd_per_million,
            output_usd_per_million=self.config.output_usd_per_million,
        )

    def estimate_for_jev_decision_steps(
        self,
        steps: int,
        *,
        input_tokens_per_step: int = 2000,
        output_tokens_per_step: int = 400,
    ) -> CostEstimate:
        """Pre-flight estimate for Jev OpenRouter decision fallback (shared ledger)."""
        steps = max(0, int(steps))
        return estimate_cost(
            input_tokens=input_tokens_per_step * steps,
            output_tokens=output_tokens_per_step * steps,
            input_usd_per_million=self.config.input_usd_per_million,
            output_usd_per_million=self.config.output_usd_per_million,
        )

    def reserve(
        self,
        estimate: CostEstimate,
        *,
        purpose: str,
    ) -> BudgetReservation:
        if not self.config.stop_when_budget_exhausted:
            # Still track, but do not hard-stop (product default keeps this True)
            pass

        snap = self.snapshot()
        needed = estimate.estimated_usd

        if needed > snap.run_remaining:
            raise BudgetExhausted(
                f"Per-run cloud cap ${snap.run_cap:.2f} would be exceeded "
                f"(need ${needed:.6f}, remaining ${snap.run_remaining:.6f})",
                period="run",
                remaining=snap.run_remaining,
            )
        if needed > snap.day_remaining:
            raise BudgetExhausted(
                f"Daily cloud cap ${snap.day_cap:.2f} would be exceeded "
                f"(need ${needed:.6f}, remaining ${snap.day_remaining:.6f})",
                period="day",
                remaining=snap.day_remaining,
            )
        if needed > snap.month_remaining:
            raise BudgetExhausted(
                f"Monthly cloud cap ${snap.month_cap:.2f} would be exceeded "
                f"(need ${needed:.6f}, remaining ${snap.month_remaining:.6f})",
                period="month",
                remaining=snap.month_remaining,
            )

        run_key, day_key, month_key = self._period_keys()
        for period_type, key in (
            ("run", run_key),
            ("day", day_key),
            ("month", month_key),
        ):
            row = self._get_or_create_ledger(period_type, key)
            row.reserved_usd = float(row.reserved_usd) + needed
            row.updated_at = utcnow()

        reservation = BudgetReservation(
            id=str(uuid.uuid4()),
            run_id=self.run_id,
            estimated_usd=needed,
            purpose=purpose,
        )
        self._open_reservations[reservation.id] = reservation
        self.session.flush()
        return reservation

    def commit(
        self,
        reservation_id: str,
        *,
        actual_usd: float,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        provider: str,
        model: str,
        purpose: str,
        latency_ms: int | None = None,
        status: str = "ok",
    ) -> ModelCall:
        reservation = self._open_reservations.pop(reservation_id, None)
        if reservation is None:
            raise KeyError(f"Unknown budget reservation: {reservation_id}")

        run_key, day_key, month_key = self._period_keys()
        for period_type, key in (
            ("run", run_key),
            ("day", day_key),
            ("month", month_key),
        ):
            row = self._get_or_create_ledger(period_type, key)
            row.reserved_usd = max(0.0, float(row.reserved_usd) - reservation.estimated_usd)
            row.actual_usd = float(row.actual_usd) + max(0.0, actual_usd)
            row.call_count = int(row.call_count) + 1
            row.updated_at = utcnow()

        call = ModelCall(
            id=str(uuid.uuid4()),
            run_id=self.run_id,
            provider=provider,
            model=model,
            purpose=purpose,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            rate_snapshot={
                "input_usd_per_million": self.config.input_usd_per_million,
                "output_usd_per_million": self.config.output_usd_per_million,
            },
            estimated_cost_usd=reservation.estimated_usd,
            actual_cost_usd=actual_usd,
            latency_ms=latency_ms,
            budget_reservation_id=reservation_id,
            status=status,
        )
        self.session.add(call)
        self.session.flush()
        return call

    def release(self, reservation_id: str) -> None:
        """Release a reservation when the provider call was never sent or failed pre-flight."""
        reservation = self._open_reservations.pop(reservation_id, None)
        if reservation is None:
            return
        run_key, day_key, month_key = self._period_keys()
        for period_type, key in (
            ("run", run_key),
            ("day", day_key),
            ("month", month_key),
        ):
            row = self._get_or_create_ledger(period_type, key)
            row.reserved_usd = max(0.0, float(row.reserved_usd) - reservation.estimated_usd)
            row.updated_at = utcnow()
        self.session.flush()

    def record_local_call(
        self,
        *,
        model: str,
        purpose: str,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        latency_ms: int | None = None,
        status: str = "ok",
    ) -> ModelCall:
        """Local calls are recorded for observability but do not touch the cloud ledger."""
        call = ModelCall(
            id=str(uuid.uuid4()),
            run_id=self.run_id,
            provider="ollama",
            model=model,
            purpose=purpose,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            rate_snapshot={},
            estimated_cost_usd=0.0,
            actual_cost_usd=0.0,
            latency_ms=latency_ms,
            budget_reservation_id=None,
            status=status,
        )
        self.session.add(call)
        self.session.flush()
        return call
