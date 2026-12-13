"""Batch runner — deterministic pipeline with hard deadline and durable state."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import json

from sqlalchemy.orm import Session

from app.adapters.fixture_discovery import FixtureDiscoveryAdapter
from app.adapters.jev_social import (
    JevSocialAdapter,
    choose_decision_provider,
    probe_kev,
)
from app.adapters.last30days import Last30DaysAdapter
from app.adapters.octosift import OctoSiftAdapter
from app.adapters.openmagpie import OpenMagpieAdapter
from app.adapters.youtube_data_api import YouTubeDataApiAdapter
from app.services.manual_intake import load_queued_intakes
from app.ai.cloud_quality import (
    CloudQualityClient,
    CloudQualityDisabled,
    CloudQualityError,
    CloudQualityResult,
)
from app.ai.drafting import generate_draft
from app.ai.ollama_client import LocalLLMClient
from app.ai.prompts.renderer import load_default_prompt
from app.ai.prompts.security import SAFETY_SYSTEM_CONSTRAINTS, build_secure_user_prompt
from app.ai.quality_checks import check_draft
from app.ai.scoring import heuristic_score, score_with_local_model
from app.config.loader import load_app_config, load_env_settings
from app.config.schema import AppConfig, EnvSettings, ModelMode
from app.db.models import BatchRun, Draft, Opportunity, utcnow
from app.db.seed import seed_from_config
from app.db.session import init_db, session_scope
from app.orchestrator.deadlines import Deadline, DeadlineExceeded
from app.orchestrator.locks import LockBusyError, RunLock
from app.orchestrator.state_machine import STAGE_BUDGET_MINUTES, BatchState, Stage
from app.services.campaign_match import match_campaign
from app.services.cost_control import BudgetExhausted, ModelBudgetManager
from app.services.deduplication import DeduplicationService
from app.services.normalization import map_raw_to_opportunity_fields
from app.services.prompt_studio import resolve_live_drafting_context
from app.services.trend_brief import load_trend_brief, save_trend_brief, today_ist
from app.paths import raw_artifacts_dir


VALID_BATCHES = {"morning", "afternoon", "evening", "manual"}


@dataclass
class BatchResult:
    run_id: str
    batch_name: str
    dry_run: bool
    status: str
    opportunities_created: int = 0
    drafts_created: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    stage_timings: dict[str, Any] = field(default_factory=dict)
    budget: dict[str, Any] = field(default_factory=dict)
    skipped_overlap: bool = False
    trend_brief: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "batch_name": self.batch_name,
            "dry_run": self.dry_run,
            "status": self.status,
            "opportunities_created": self.opportunities_created,
            "drafts_created": self.drafts_created,
            "warnings": self.warnings,
            "errors": self.errors,
            "stage_timings": self.stage_timings,
            "budget": self.budget,
            "skipped_overlap": self.skipped_overlap,
            "trend_brief": self.trend_brief,
        }


class BatchRunner:
    def __init__(
        self,
        *,
        config: AppConfig | None = None,
        settings: EnvSettings | None = None,
        db_path: Path | None = None,
        lock: RunLock | None = None,
        use_local_model: bool | None = None,
    ) -> None:
        self.config = config or load_app_config()
        self.settings = settings or load_env_settings()
        self.db_path = db_path
        self.lock = lock or RunLock()
        # Explicit override for tests; default: try local when not dry heuristics-only
        self.use_local_model = use_local_model

    def run(self, *, batch_name: str = "manual", dry_run: bool = True) -> BatchResult:
        if batch_name not in VALID_BATCHES:
            raise ValueError(f"Invalid batch_name: {batch_name}")

        init_db(self.db_path)
        run_id = str(uuid.uuid4())

        try:
            self.lock.acquire(run_id=run_id, batch_name=batch_name)
        except LockBusyError as exc:
            return BatchResult(
                run_id=run_id,
                batch_name=batch_name,
                dry_run=dry_run,
                status="skipped",
                warnings=[str(exc)],
                skipped_overlap=True,
            )

        try:
            with session_scope(self.db_path) as session:
                seed_from_config(session, self.config)
                return self._execute(session, run_id=run_id, batch_name=batch_name, dry_run=dry_run)
        finally:
            self.lock.release(run_id=run_id)

    def _execute(
        self,
        session: Session,
        *,
        run_id: str,
        batch_name: str,
        dry_run: bool,
    ) -> BatchResult:
        timeout = self.config.schedule.run_timeout_minutes
        deadline = Deadline.from_minutes(timeout, label="batch")
        state = BatchState(run_id=run_id, batch_name=batch_name, dry_run=dry_run)

        batch = BatchRun(
            id=run_id,
            batch_name=batch_name,
            status="running",
            dry_run=dry_run,
            started_at=utcnow(),
            deadline_at=deadline.ends_at,
            effective_config_snapshot=self.config.redacted_dict(),
        )
        session.add(batch)
        session.flush()

        budget = ModelBudgetManager(
            session,
            self.config.models.cloud_quality,
            run_id=run_id,
            timezone_name=self.config.app.timezone,
        )

        raw_items: list[dict[str, Any]] = []
        normalized: list[dict[str, Any]] = []
        created_opps: list[Opportunity] = []
        trend_brief_info: dict[str, Any] = {}

        try:
            # ---- BOOTSTRAP ----
            state.begin(Stage.BOOTSTRAP)
            deadline.check()
            local_cfg = self.config.models.local.model_copy(
                update={
                    "base_url": self.settings.ollama_base_url(self.config.models.local.base_url)
                }
            )
            local_client = LocalLLMClient(local_cfg)
            available, avail_msg = local_client.is_available()
            want_local = (
                self.use_local_model
                if self.use_local_model is not None
                else (not dry_run and available)
            )
            # Dry-run uses heuristics by default so CI/offline is deterministic.
            # Operator can still point use_local_model=True in tests.
            if dry_run and self.use_local_model is not True:
                want_local = False
            if not available:
                state.warnings.append(f"Local model unavailable: {avail_msg}")
            state.complete(
                Stage.BOOTSTRAP,
                local_model_available=available,
                local_model_message=avail_msg,
                model_mode=self.config.models.mode.value,
                dry_run=dry_run,
            )

            # ---- DISCOVERY ----
            state.begin(Stage.DISCOVERY)
            deadline.check()
            discovery_deadline = deadline.child(
                STAGE_BUDGET_MINUTES[Stage.DISCOVERY] * 60,
                label="discovery",
            )
            adapter_statuses: dict[str, Any] = {}
            brief_date = today_ist(self.config.app.timezone)
            l30_cfg = self.config.integrations.last30days
            run_last30 = (
                l30_cfg.enabled
                and batch_name == (l30_cfg.run_in_batch or "morning")
            )

            # --- Last30Days: morning only; other batches reuse today's brief ---
            if run_last30:
                l30 = Last30DaysAdapter(
                    exclude_reddit=not l30_cfg.reddit_source_enabled,
                    use_paid_reranking=l30_cfg.use_paid_reranking,
                )
                l30_result = l30.discover(dry_run=dry_run)
                state.warnings.extend(l30_result.warnings)
                state.errors.extend(l30_result.errors)
                brief_meta = (l30_result.metadata or {}).get("brief") or {}
                if brief_meta:
                    row = save_trend_brief(
                        session,
                        brief_date=brief_date,
                        run_id=run_id,
                        topics=list(brief_meta.get("topics") or []),
                        evidence=list(brief_meta.get("evidence") or []),
                        research_brief=str(brief_meta.get("domain") or "last30days discovery"),
                        raw_artifact_path=l30_result.artifact_path,
                    )
                    trend_brief_info = {
                        "action": "created",
                        "brief_date": row.brief_date,
                        "topic_count": len(row.topics or []),
                        "artifact": l30_result.artifact_path,
                        "status": l30_result.status,
                    }
                else:
                    trend_brief_info = {
                        "action": "failed",
                        "status": l30_result.status,
                        "errors": l30_result.errors,
                    }
                # Trend seeds are optional; do not flood the queue with weak monitor items
                adapter_statuses["last30days"] = {
                    "status": l30_result.status,
                    "count": len(brief_meta.get("topics") or []),
                    "artifact": l30_result.artifact_path,
                    "ran": True,
                }
            else:
                existing = load_trend_brief(session, brief_date)
                if existing is not None:
                    trend_brief_info = {
                        "action": "reused",
                        "brief_date": existing.brief_date,
                        "topic_count": len(existing.topics or []),
                        "artifact": existing.raw_artifact_path,
                    }
                    state.warnings.append(
                        f"Reusing TrendBrief for {existing.brief_date} "
                        f"({len(existing.topics or [])} topics); Last30Days not invoked."
                    )
                else:
                    trend_brief_info = {
                        "action": "missing",
                        "brief_date": brief_date,
                    }
                    state.warnings.append(
                        f"No TrendBrief for {brief_date}; Last30Days runs only in "
                        f"{l30_cfg.run_in_batch!r} batch."
                    )
                adapter_statuses["last30days"] = {
                    "status": "skipped",
                    "ran": False,
                    "reason": f"batch={batch_name} (only {l30_cfg.run_in_batch})",
                }

            jev_cfg = self.config.integrations.jev_social
            jev_models = self.config.models.jev
            instagram_research = self.config.instagram.research_enabled and jev_cfg.enabled

            octo_cfg = self.config.integrations.octosift
            yt_cfg = self.config.integrations.youtube_data_api

            if dry_run:
                adapters: list[Any] = [FixtureDiscoveryAdapter()]
                if self.config.integrations.openmagpie.enabled:
                    adapters.append(OpenMagpieAdapter())
                if octo_cfg.enabled and octo_cfg.dry_run_enabled:
                    adapters.append(
                        OctoSiftAdapter(
                            live_collection_enabled=octo_cfg.live_collection_enabled,
                            live_access_approval_recorded=octo_cfg.live_access_approval_recorded,
                            reddit_live_collection_enabled=self.config.reddit.live_collection_enabled,
                            block_reason=self.config.reddit.block_reason,
                            approved_subreddits=list(self.config.reddit.approved_subreddits),
                        )
                    )
                if instagram_research:
                    adapters.append(
                        JevSocialAdapter(
                            max_steps=min(
                                jev_cfg.max_steps_per_run,
                                self.config.limits.max_jev_steps_per_run,
                            ),
                            result_limit=jev_cfg.result_limit,
                            local_kev_enabled=jev_cfg.local_kev_enabled,
                            openrouter_enabled=jev_cfg.openrouter_enabled,
                            preferred_decision_provider=jev_models.preferred_decision_provider,
                            kev_url=jev_cfg.kev_system_one_url,
                            kev_model=jev_cfg.kev_model,
                            in_docker=self.settings.oldo_in_docker,
                        )
                    )
                if yt_cfg.enabled and self.config.youtube.discovery_enabled:
                    adapters.append(
                        YouTubeDataApiAdapter(
                            api_key=self.settings.youtube_data_api_key,
                            enabled=True,
                            max_results_per_query=yt_cfg.max_results_per_query,
                            max_queries_per_run=yt_cfg.max_queries_per_run,
                            fetch_comment_sample=yt_cfg.fetch_comment_sample,
                            max_comment_threads=yt_cfg.max_comment_threads,
                            queries=list(yt_cfg.default_queries),
                        )
                    )
                for adapter in adapters:
                    result = adapter.discover(dry_run=True)
                    raw_items.extend(result.items)
                    state.warnings.extend(result.warnings)
                    state.errors.extend(result.errors)
                    adapter_statuses[adapter.name] = {
                        "status": result.status,
                        "count": len(result.items),
                        "artifact": result.artifact_path,
                    }
                # Queued manual intakes (operator-pasted URLs)
                if self.config.reddit.manual_url_intake_enabled:
                    queued = load_queued_intakes(clear=False)
                    raw_items.extend(queued)
                    adapter_statuses["manual_intake"] = {
                        "status": "dry_run" if queued else "skipped",
                        "count": len(queued),
                    }
                batch.adapter_statuses = adapter_statuses
            else:
                om_cfg = self.config.integrations.openmagpie
                if om_cfg.enabled:
                    om = OpenMagpieAdapter()
                    om_result = om.discover(dry_run=False)
                    raw_items.extend(om_result.items)
                    state.warnings.extend(om_result.warnings)
                    state.errors.extend(om_result.errors)
                    adapter_statuses["openmagpie"] = {
                        "status": om_result.status,
                        "count": len(om_result.items),
                        "metadata": om_result.metadata,
                    }
                else:
                    adapter_statuses["openmagpie"] = {
                        "status": "skipped",
                        "reason": "integrations.openmagpie.enabled is false",
                    }

                if instagram_research:
                    jev_reservation_id: str | None = None
                    cloud_budget_ok = True
                    # Pre-reserve OpenRouter decision budget only if we may need fallback.
                    # Local Kev path does not consume cloud budget.
                    try:
                        kev_probe = (
                            probe_kev(url=jev_cfg.kev_system_one_url)
                            if jev_cfg.local_kev_enabled
                            else {"ok": False, "reason": "disabled"}
                        )
                        preview = choose_decision_provider(
                            local_kev_enabled=jev_cfg.local_kev_enabled,
                            openrouter_enabled=jev_cfg.openrouter_enabled,
                            openrouter_key_present=self.settings.has_openrouter(),
                            preferred=jev_models.preferred_decision_provider,
                            kev_url=jev_cfg.kev_system_one_url,
                            kev_model=jev_cfg.kev_model,
                            kev_probe=kev_probe,
                        )
                        if preview.provider == "openrouter" and jev_models.share_cloud_budget:
                            estimate = budget.estimate_for_jev_decision_steps(
                                jev_cfg.max_steps_per_run,
                                input_tokens_per_step=jev_models.cloud_decision_input_tokens_per_step,
                                output_tokens_per_step=jev_models.cloud_decision_output_tokens_per_step,
                            )
                            reservation = budget.reserve(
                                estimate, purpose="jev_decision_fallback"
                            )
                            jev_reservation_id = reservation.id
                    except BudgetExhausted as exc:
                        cloud_budget_ok = False
                        state.warnings.append(
                            f"Jev OpenRouter fallback blocked by shared budget: {exc}"
                        )

                    jev = JevSocialAdapter(
                        max_steps=min(
                            jev_cfg.max_steps_per_run,
                            self.config.limits.max_jev_steps_per_run,
                        ),
                        result_limit=jev_cfg.result_limit,
                        local_kev_enabled=jev_cfg.local_kev_enabled,
                        openrouter_enabled=jev_cfg.openrouter_enabled,
                        preferred_decision_provider=jev_models.preferred_decision_provider,
                        kev_url=jev_cfg.kev_system_one_url,
                        kev_model=jev_cfg.kev_model,
                        openrouter_api_key=self.settings.openrouter_api_key,
                        in_docker=self.settings.oldo_in_docker,
                    )
                    jev_result = jev.discover(
                        dry_run=False, cloud_budget_ok=cloud_budget_ok
                    )
                    raw_items.extend(jev_result.items)
                    state.warnings.extend(jev_result.warnings)
                    state.errors.extend(jev_result.errors)
                    adapter_statuses["jev_social"] = {
                        "status": jev_result.status,
                        "count": len(jev_result.items),
                        "artifact": jev_result.artifact_path,
                        "metadata": {
                            k: jev_result.metadata.get(k)
                            for k in (
                                "decision_provider",
                                "read_only",
                                "report_synthesis",
                                "pin",
                            )
                            if jev_result.metadata
                        },
                    }
                    if jev_reservation_id:
                        provider_used = (jev_result.metadata or {}).get(
                            "decision_provider"
                        )
                        if provider_used == "openrouter":
                            budget.commit(
                                jev_reservation_id,
                                actual_usd=budget.estimate_for_jev_decision_steps(
                                    jev_cfg.max_steps_per_run,
                                    input_tokens_per_step=jev_models.cloud_decision_input_tokens_per_step,
                                    output_tokens_per_step=jev_models.cloud_decision_output_tokens_per_step,
                                ).estimated_usd,
                                provider="openrouter",
                                model=jev_models.cloud_fallback_model,
                                purpose="jev_decision_fallback",
                                status="ok" if jev_result.status in {"ok", "partial"} else "error",
                            )
                        else:
                            budget.release(jev_reservation_id)
                else:
                    adapter_statuses["jev_social"] = {
                        "status": "skipped",
                        "reason": "instagram.research_enabled or jev_social.enabled is false",
                    }

                if octo_cfg.enabled:
                    octo = OctoSiftAdapter(
                        live_collection_enabled=octo_cfg.live_collection_enabled,
                        live_access_approval_recorded=octo_cfg.live_access_approval_recorded,
                        reddit_live_collection_enabled=self.config.reddit.live_collection_enabled,
                        block_reason=self.config.reddit.block_reason,
                        approved_subreddits=list(self.config.reddit.approved_subreddits),
                    )
                    octo_result = octo.discover(dry_run=False)
                    raw_items.extend(octo_result.items)
                    state.warnings.extend(octo_result.warnings)
                    state.errors.extend(octo_result.errors)
                    adapter_statuses["octosift"] = {
                        "status": octo_result.status,
                        "count": len(octo_result.items),
                        "artifact": octo_result.artifact_path,
                        "gate_open": (octo_result.metadata or {}).get("gate_open"),
                    }
                else:
                    adapter_statuses["octosift"] = {"status": "skipped"}

                if yt_cfg.enabled and self.config.youtube.discovery_enabled:
                    yt = YouTubeDataApiAdapter(
                        api_key=self.settings.youtube_data_api_key,
                        enabled=True,
                        max_results_per_query=yt_cfg.max_results_per_query,
                        max_queries_per_run=yt_cfg.max_queries_per_run,
                        fetch_comment_sample=yt_cfg.fetch_comment_sample,
                        max_comment_threads=yt_cfg.max_comment_threads,
                        queries=list(yt_cfg.default_queries),
                    )
                    yt_result = yt.discover(dry_run=False)
                    raw_items.extend(yt_result.items)
                    state.warnings.extend(yt_result.warnings)
                    state.errors.extend(yt_result.errors)
                    adapter_statuses["youtube_data_api"] = {
                        "status": yt_result.status,
                        "count": len(yt_result.items),
                        "artifact": yt_result.artifact_path,
                        "quota": (yt_result.metadata or {}).get("quota"),
                    }
                else:
                    adapter_statuses["youtube_data_api"] = {"status": "skipped"}

                if self.config.reddit.manual_url_intake_enabled:
                    queued = load_queued_intakes(clear=True)
                    raw_items.extend(queued)
                    adapter_statuses["manual_intake"] = {
                        "status": "ok" if queued else "skipped",
                        "count": len(queued),
                    }

                batch.adapter_statuses = adapter_statuses
            discovery_deadline.check()
            state.complete(
                Stage.DISCOVERY,
                raw_count=len(raw_items),
                trend_brief=trend_brief_info,
            )

            # ---- NORMALIZE / DEDUPE ----
            state.begin(Stage.NORMALIZE)
            deadline.check()
            mapped: list[dict[str, Any]] = []
            for raw in raw_items:
                try:
                    mapped.append(map_raw_to_opportunity_fields(raw))
                except ValueError as exc:
                    state.warnings.append(f"Skip invalid item: {exc}")
            deduper = DeduplicationService(session)
            normalized, dupes = deduper.filter_raw_items(mapped)
            state.complete(
                Stage.NORMALIZE,
                normalized=len(normalized),
                duplicates=len(dupes),
            )

            # ---- CONTEXT (bounded; fixtures already carry excerpts) ----
            state.begin(Stage.CONTEXT)
            deadline.check()
            # Persist lightweight context artifact for debugging
            artifact = raw_artifacts_dir() / f"{run_id}_normalized.json"
            artifact.write_text(
                json.dumps(normalized, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            state.complete(Stage.CONTEXT, artifact=str(artifact), enriched=len(normalized))

            # ---- LOCAL AI ----
            state.begin(Stage.LOCAL_AI)
            deadline.check()
            local_pending = False
            campaigns_by_id = {c.id: c for c in self.config.campaigns}

            for item in normalized:
                deadline.check()
                campaign = match_campaign(
                    title=item.get("title"),
                    excerpt=item.get("content_excerpt"),
                    campaigns=self.config.campaigns,
                    explicit_id=item.get("campaign_id"),
                )
                if campaign is not None:
                    item["campaign_id"] = campaign.id
                keywords = list(campaign.keywords) if campaign else []
                # Fall back to all enabled keywords so unscoped adapter hits still score
                if not keywords:
                    keywords = [
                        kw
                        for c in self.config.campaigns
                        if c.enabled
                        for kw in c.keywords
                    ]
                campaign_name = campaign.name if campaign else "general"

                if want_local and available:
                    try:
                        score = score_with_local_model(
                            local_client,
                            item,
                            campaign_name=campaign_name,
                            keywords=keywords,
                        )
                        if score.model_meta:
                            budget.record_local_call(
                                model=score.model_meta.get("model", self.config.models.local.model),
                                purpose="local_classification",
                                prompt_tokens=score.model_meta.get("prompt_tokens"),
                                completion_tokens=score.model_meta.get("completion_tokens"),
                                latency_ms=score.model_meta.get("latency_ms"),
                            )
                    except Exception as exc:  # noqa: BLE001
                        state.warnings.append(f"Local scoring failed; using heuristic: {exc}")
                        score = heuristic_score(item, keywords=keywords)
                        local_pending = True
                else:
                    score = heuristic_score(item, keywords=keywords)

                allow_oldo = item.get("promotion_allowed") == "allowed"
                prompt_ctx = resolve_live_drafting_context(
                    session,
                    platform=str(item.get("platform") or ""),
                    batch_name=batch_name,
                )
                draft = generate_draft(
                    item,
                    campaign_name=campaign_name,
                    allow_oldo=allow_oldo,
                    client=local_client if want_local else None,
                    use_local=want_local and available,
                    prompt_ctx=prompt_ctx,
                )
                if draft.source == "heuristic" and want_local:
                    local_pending = True
                if draft.model_meta:
                    budget.record_local_call(
                        model=draft.model_meta.get("model", self.config.models.local.model),
                        purpose="local_draft",
                        prompt_tokens=draft.model_meta.get("prompt_tokens"),
                        completion_tokens=draft.model_meta.get("completion_tokens"),
                        latency_ms=draft.model_meta.get("latency_ms"),
                    )

                quality = check_draft(
                    draft.text,
                    promotion_allowed=str(item.get("promotion_allowed") or "unknown"),
                    source_title=item.get("title"),
                )

                review_status = "needs_review"
                if not score.relevant or score.recommended_action == "ignore":
                    review_status = "rejected"
                elif quality.ok and draft.text:
                    review_status = "drafted"

                opp = Opportunity(
                    id=str(uuid.uuid4()),
                    platform=item["platform"],
                    source_adapter=item["source_adapter"],
                    source_external_id=item.get("source_external_id"),
                    source_url=item["source_url"],
                    canonical_source_key=item["canonical_source_key"],
                    author_display_name=item.get("author_display_name"),
                    community_name=item.get("community_name"),
                    title=item.get("title"),
                    content_excerpt=item.get("content_excerpt"),
                    discovered_at=utcnow(),
                    campaign_id=item.get("campaign_id"),
                    evidence=item.get("evidence") or [],
                    source_metadata={
                        **(item.get("source_metadata") or {}),
                        "score_source": score.source,
                        "draft_source": draft.source,
                        "quality": quality.to_dict(),
                        "needs_nuanced_review": score.needs_nuanced_review,
                    },
                    relevance_score=score.contextual_relevance,
                    conversation_score=score.conversation_potential,
                    engagement_quality_score=score.engagement_quality,
                    promotion_suitability_score=score.promotion_suitability,
                    overall_score=score.overall,
                    reason_selected=score.reason,
                    recommended_action=score.recommended_action,
                    draft_text=draft.text if review_status != "rejected" else None,
                    disclosure_required=quality.disclosure_required,
                    promotion_allowed=str(item.get("promotion_allowed") or "unknown"),
                    review_status=review_status,
                    run_id=run_id,
                )
                session.add(opp)
                session.flush()

                if opp.draft_text:
                    session.add(
                        Draft(
                            id=str(uuid.uuid4()),
                            opportunity_id=opp.id,
                            text=opp.draft_text,
                            version=1,
                            model_provider=draft.source,
                            model_name=(
                                (draft.model_meta or {}).get("model")
                                if draft.model_meta
                                else "heuristic"
                            ),
                            disclosure_ok=quality.disclosure_ok,
                            review_status=review_status,
                        )
                    )
                created_opps.append(opp)

            if local_pending and not available:
                state.mark_pending(Stage.LOCAL_AI, "Ollama unavailable; heuristic scores/drafts saved")
            else:
                state.complete(
                    Stage.LOCAL_AI,
                    opportunities=len(created_opps),
                    used_local_model=want_local and available,
                )

            # ---- CLOUD QUALITY PASS ----
            state.begin(Stage.CLOUD_QUALITY)
            deadline.check()
            cloud_mode = self.config.models.mode == ModelMode.HYBRID
            cloud_client = CloudQualityClient(
                self.config.models.cloud_quality,
                self.settings,
                budget,
            )
            reviewed = 0
            skipped_budget = 0
            skipped_other = 0

            # Selection: top N by score, max 40, prefer needs_nuanced_review / high score
            max_items = min(
                self.config.models.cloud_quality.max_items_per_run,
                self.config.limits.max_cloud_quality_items_per_run,
                40,
            )
            default_top = min(20, max_items)
            candidates = [
                o
                for o in created_opps
                if o.review_status in {"drafted", "needs_review"} and o.draft_text
            ]
            candidates.sort(
                key=lambda o: (
                    1 if (o.source_metadata or {}).get("needs_nuanced_review") else 0,
                    o.overall_score,
                ),
                reverse=True,
            )
            # Prefer nuanced + high score; take up to default_top unless more flagged
            selected = candidates[:default_top]

            can_cloud = (
                cloud_mode
                and cloud_client.enabled
                and not dry_run  # dry-run never spends money
            )
            if dry_run:
                state.skip(
                    Stage.CLOUD_QUALITY,
                    "DRY-RUN: cloud quality pass skipped (no spend). "
                    "Use hybrid mode + OpenRouter key on a live run to enable.",
                )
            elif not cloud_mode:
                state.skip(Stage.CLOUD_QUALITY, "Model mode is local_only")
            elif not cloud_client.enabled:
                state.skip(
                    Stage.CLOUD_QUALITY,
                    "Cloud quality disabled or OPENROUTER_API_KEY not configured",
                )
            else:
                for opp in selected:
                    deadline.check()
                    try:
                        system = (
                            SAFETY_SYSTEM_CONSTRAINTS
                            + "\n\n"
                            + load_default_prompt("cloud_quality")
                        )
                        user = build_secure_user_prompt(
                            task="Improve or critique this draft.",
                            source_blocks={
                                "SOURCE_CONTENT": f"{opp.title}\n\n{opp.content_excerpt}",
                                "LOCAL_DRAFT": opp.draft_text,
                                "PROMOTION_POLICY": opp.promotion_allowed,
                            },
                        )
                        result: CloudQualityResult = cloud_client.review(
                            system=system, user=user
                        )
                        if result.draft:
                            opp.draft_text = result.draft
                            session.add(
                                Draft(
                                    id=str(uuid.uuid4()),
                                    opportunity_id=opp.id,
                                    text=result.draft,
                                    version=2,
                                    model_provider="openrouter",
                                    model_name=result.model,
                                    disclosure_ok=check_draft(
                                        result.draft,
                                        promotion_allowed=opp.promotion_allowed,
                                        source_title=opp.title,
                                    ).disclosure_ok,
                                    review_status="needs_review",
                                )
                            )
                        opp.cloud_quality_pass = "completed"
                        meta = dict(opp.source_metadata or {})
                        meta["cloud_quality"] = result.to_dict()
                        opp.source_metadata = meta
                        opp.review_status = "needs_review"
                        reviewed += 1
                    except BudgetExhausted as exc:
                        opp.cloud_quality_pass = "skipped_or_failed"
                        meta = dict(opp.source_metadata or {})
                        meta["cloud_quality"] = {"skipped": True, "skip_reason": str(exc)}
                        opp.source_metadata = meta
                        skipped_budget += 1
                        state.warnings.append(str(exc))
                        break  # stop further cloud calls
                    except (CloudQualityError, CloudQualityDisabled) as exc:
                        opp.cloud_quality_pass = "skipped_or_failed"
                        meta = dict(opp.source_metadata or {})
                        meta["cloud_quality"] = {"skipped": True, "skip_reason": str(exc)}
                        opp.source_metadata = meta
                        skipped_other += 1
                        state.warnings.append(str(exc))
                state.complete(
                    Stage.CLOUD_QUALITY,
                    reviewed=reviewed,
                    skipped_budget=skipped_budget,
                    skipped_other=skipped_other,
                    selected=len(selected),
                )

            # ---- PERSIST ----
            state.begin(Stage.PERSIST)
            deadline.check()
            batch.status = "completed"
            batch.ended_at = utcnow()
            batch.stage_timings = state.timings_dict()
            batch.errors = list(state.errors)
            batch.warnings = list(state.warnings)
            session.flush()
            state.complete(
                Stage.PERSIST,
                opportunities=len(created_opps),
                drafts=sum(1 for o in created_opps if o.draft_text),
            )
            state.current = Stage.DONE

            snap = budget.snapshot()
            return BatchResult(
                run_id=run_id,
                batch_name=batch_name,
                dry_run=dry_run,
                status="completed",
                opportunities_created=len(created_opps),
                drafts_created=sum(1 for o in created_opps if o.draft_text),
                warnings=list(state.warnings),
                errors=list(state.errors),
                stage_timings=state.timings_dict(),
                budget=snap.to_dict(),
                trend_brief=trend_brief_info,
            )

        except DeadlineExceeded as exc:
            batch.status = "deadline_exceeded"
            batch.ended_at = utcnow()
            batch.stage_timings = state.timings_dict()
            batch.errors = list(state.errors) + [str(exc)]
            batch.warnings = list(state.warnings)
            session.flush()
            return BatchResult(
                run_id=run_id,
                batch_name=batch_name,
                dry_run=dry_run,
                status="deadline_exceeded",
                opportunities_created=len(created_opps),
                drafts_created=sum(1 for o in created_opps if o.draft_text),
                warnings=list(state.warnings),
                errors=[str(exc)],
                stage_timings=state.timings_dict(),
                budget=budget.snapshot().to_dict(),
                trend_brief=trend_brief_info,
            )
        except Exception as exc:  # noqa: BLE001
            state.fail(state.current, str(exc))
            batch.status = "failed"
            batch.ended_at = utcnow()
            batch.stage_timings = state.timings_dict()
            batch.errors = list(state.errors)
            batch.warnings = list(state.warnings)
            session.flush()
            return BatchResult(
                run_id=run_id,
                batch_name=batch_name,
                dry_run=dry_run,
                status="failed",
                opportunities_created=len(created_opps),
                drafts_created=sum(1 for o in created_opps if o.draft_text),
                warnings=list(state.warnings),
                errors=[str(exc)],
                stage_timings=state.timings_dict(),
                budget=budget.snapshot().to_dict(),
                trend_brief=trend_brief_info,
            )
