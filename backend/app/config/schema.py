"""Pydantic schemas for campaign and environment configuration."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppMode(str, Enum):
    LOCAL_ONLY = "local_only"
    HYBRID = "hybrid"


class ModelMode(str, Enum):
    LOCAL_ONLY = "local_only"
    HYBRID = "hybrid"


class Platform(str, Enum):
    YOUTUBE = "youtube"
    INSTAGRAM = "instagram"
    REDDIT = "reddit"
    RSS = "rss"
    HACKER_NEWS = "hacker_news"
    PRODUCT_HUNT = "product_hunt"
    OTHER = "other"


class Priority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class EnvSettings(BaseSettings):
    """Secrets and runtime paths from environment / .env only."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    openrouter_api_key: str | None = Field(default=None, alias="OPENROUTER_API_KEY")
    youtube_data_api_key: str | None = Field(default=None, alias="YOUTUBE_DATA_API_KEY")
    product_hunt_token: str | None = Field(default=None, alias="PRODUCT_HUNT_TOKEN")
    openmagpie_webhook_secret: str | None = Field(
        default=None, alias="OPENMAGPIE_WEBHOOK_SECRET"
    )
    oldo_env: str = Field(default="development", alias="OLDO_ENV")
    oldo_data_dir: str = Field(default="data", alias="OLDO_DATA_DIR")
    oldo_config_dir: str = Field(default="config", alias="OLDO_CONFIG_DIR")
    oldo_bind_host: str = Field(default="127.0.0.1", alias="OLDO_BIND_HOST")
    oldo_api_port: int = Field(default=8787, alias="OLDO_API_PORT")
    # Hybrid Docker: set OLDO_IN_DOCKER=1 so the process may bind 0.0.0.0 *inside*
    # the container. Compose must still publish only to 127.0.0.1 on the host.
    oldo_in_docker: bool = Field(default=False, alias="OLDO_IN_DOCKER")
    # Reach host Ollama from a container, e.g. http://host.docker.internal:11434/v1
    oldo_ollama_base_url: str | None = Field(default=None, alias="OLDO_OLLAMA_BASE_URL")

    @model_validator(mode="after")
    def validate_bind_host(self) -> EnvSettings:
        allowed = {"127.0.0.1", "localhost", "::1"}
        if self.oldo_in_docker:
            allowed = allowed | {"0.0.0.0"}
        if self.oldo_bind_host not in allowed:
            raise ValueError(
                f"OLDO_BIND_HOST must be one of {sorted(allowed)}; got {self.oldo_bind_host!r}. "
                "Use OLDO_IN_DOCKER=1 only inside Compose (publish to 127.0.0.1 on the host)."
            )
        return self

    def has_openrouter(self) -> bool:
        return bool(self.openrouter_api_key and self.openrouter_api_key.strip())

    def has_youtube_key(self) -> bool:
        return bool(self.youtube_data_api_key and self.youtube_data_api_key.strip())

    def ollama_base_url(self, configured: str) -> str:
        if self.oldo_ollama_base_url and self.oldo_ollama_base_url.strip():
            return self.oldo_ollama_base_url.strip().rstrip("/")
        return configured.rstrip("/")


class AppMeta(BaseModel):
    name: str = "Oldo Growth Agent"
    website: str = "https://oldo.social"
    timezone: str = "Asia/Kolkata"
    mode: AppMode = AppMode.LOCAL_ONLY


class ScheduleConfig(BaseModel):
    enabled: bool = True
    times: list[str] = Field(default_factory=lambda: ["09:00", "14:00", "20:00"])
    run_timeout_minutes: int = Field(default=30, ge=1, le=120)
    prevent_overlap: bool = True


class LimitsConfig(BaseModel):
    max_candidates_per_platform_per_run: int = 8
    target_qualified_opportunities_per_platform_per_day: int = 20
    max_context_fetches_per_platform_per_run: int = 8
    max_drafts_per_platform_per_run: int = 6
    max_jev_steps_per_run: int = 8
    max_model_concurrency: int = 1
    max_cloud_concurrency: int = 1
    max_cloud_quality_items_per_run: int = Field(default=40, le=40)


class CampaignDef(BaseModel):
    id: str
    name: str
    enabled: bool = True
    keywords: list[str] = Field(default_factory=list)
    platforms: list[str] = Field(default_factory=list)
    priority: Priority = Priority.MEDIUM


class ConnectorFlags(BaseModel):
    rss: bool = True
    hacker_news: bool = True
    product_hunt: bool = False
    reddit: bool = False
    youtube: bool = False
    x: bool = False


class OpenMagpieConfig(BaseModel):
    enabled: bool = True
    one_pass_only: bool = True
    background_jobs: bool = False
    connectors: ConnectorFlags = Field(default_factory=ConnectorFlags)

    @model_validator(mode="after")
    def enforce_safety(self) -> OpenMagpieConfig:
        if self.background_jobs:
            raise ValueError("OpenMagpie background_jobs must remain false in v1")
        if not self.one_pass_only:
            raise ValueError("OpenMagpie one_pass_only must remain true in v1")
        if self.connectors.reddit or self.connectors.youtube or self.connectors.x:
            raise ValueError(
                "OpenMagpie reddit/youtube/x connectors must stay disabled "
                "(use dedicated adapters / official APIs)"
            )
        return self


class OctoSiftConfig(BaseModel):
    enabled: bool = True
    dry_run_enabled: bool = True
    live_collection_enabled: bool = False
    live_access_approval_recorded: bool = False
    one_shot_only: bool = True
    ollama_base_url_hint: str = "http://127.0.0.1:11434/v1"

    @model_validator(mode="after")
    def enforce_one_shot_and_gate(self) -> OctoSiftConfig:
        if not self.one_shot_only:
            raise ValueError("OctoSift one_shot_only must remain true in v1 (no continuous worker)")
        if self.live_collection_enabled and not self.live_access_approval_recorded:
            raise ValueError(
                "octosift.live_collection_enabled requires live_access_approval_recorded=true "
                "(record Reddit commercial-use permission first)"
            )
        return self


class Last30DaysConfig(BaseModel):
    enabled: bool = True
    run_once_daily: bool = True
    run_in_batch: str = "morning"
    use_paid_reranking: bool = False
    reddit_source_enabled: bool = False
    publish_library: bool = False


class JevSocialConfig(BaseModel):
    enabled: bool = True
    read_only: bool = True
    selected_research_identity_id: str = "team_member_1"
    max_steps_per_run: int = Field(default=8, ge=1, le=30)
    result_limit: int = Field(default=4, ge=1, le=100)
    platforms_allowed: list[str] = Field(default_factory=lambda: ["instagram"])
    openrouter_enabled: bool = True
    local_kev_enabled: bool = True
    kev_system_one_url: str = "http://127.0.0.1:8009/v1/systemone"
    kev_model: str = "kev-latest"
    kev_timeout_ms: int = Field(default=120_000, ge=1000, le=600_000)

    @model_validator(mode="after")
    def enforce_read_only(self) -> JevSocialConfig:
        if not self.read_only:
            raise ValueError("Jev Social must remain read_only in v1")
        allowed = {p.lower() for p in self.platforms_allowed}
        if allowed != {"instagram"}:
            raise ValueError("Jev Social v1 allows only platforms_allowed: [instagram]")
        if not self.kev_system_one_url.startswith("http://"):
            raise ValueError("kev_system_one_url must be plain HTTP loopback")
        if "/v1/systemone" not in self.kev_system_one_url:
            raise ValueError("kev_system_one_url must include /v1/systemone")
        return self


class YouTubeDataApiConfig(BaseModel):
    enabled: bool = True
    discovery_only: bool = True
    api_key_secret_name: str = "YOUTUBE_DATA_API_KEY"
    publishing_api_enabled: bool = False
    max_results_per_query: int = Field(default=5, ge=1, le=25)
    max_queries_per_run: int = Field(default=4, ge=1, le=10)
    fetch_comment_sample: bool = True
    max_comment_threads: int = Field(default=5, ge=0, le=20)
    default_queries: list[str] = Field(
        default_factory=lambda: [
            "anime theories explained",
            "history mysteries debate",
            "philosophy psychology discussion",
            "gaming lore explained",
        ]
    )

    @model_validator(mode="after")
    def no_api_publish(self) -> YouTubeDataApiConfig:
        if self.publishing_api_enabled:
            raise ValueError("YouTube API publishing must stay disabled in v1")
        if not self.discovery_only:
            raise ValueError("YouTube discovery_only must remain true in v1")
        return self


class IntegrationsConfig(BaseModel):
    openmagpie: OpenMagpieConfig = Field(default_factory=OpenMagpieConfig)
    octosift: OctoSiftConfig = Field(default_factory=OctoSiftConfig)
    last30days: Last30DaysConfig = Field(default_factory=Last30DaysConfig)
    jev_social: JevSocialConfig = Field(default_factory=JevSocialConfig)
    youtube_data_api: YouTubeDataApiConfig = Field(default_factory=YouTubeDataApiConfig)


class RedditGateConfig(BaseModel):
    live_collection_enabled: bool = False
    block_reason: str = (
        "Await Reddit commercial-use permission and verify connector access path."
    )
    approved_subreddits: list[str] = Field(default_factory=list)
    manual_url_intake_enabled: bool = True


class InstagramConfig(BaseModel):
    research_enabled: bool = True
    publishing_mode: str = "assisted_manual"


class YouTubeConfig(BaseModel):
    discovery_enabled: bool = True
    publishing_mode: str = "assisted_manual"


class LocalModelConfig(BaseModel):
    provider: str = "ollama"
    base_url: str = "http://127.0.0.1:11434/v1"
    model: str = "qwen3.5:2b"
    fallback_model: str = "qwen3.5:0.8b"
    context_tokens: int = 4096
    concurrency: int = Field(default=1, ge=1, le=1)


class CloudQualityConfig(BaseModel):
    enabled_when_configured: bool = True
    provider: str = "openrouter"
    model: str = "google/gemini-3.1-flash-lite"
    max_items_per_run: int = Field(default=40, le=40)
    max_input_tokens_per_item: int = 4000
    max_output_tokens_per_item: int = 600
    max_spend_usd_per_run: float = Field(default=0.20, gt=0)
    max_spend_usd_per_day: float = Field(default=0.60, gt=0)
    max_spend_usd_per_month: float = Field(default=15.00, gt=0)
    stop_when_budget_exhausted: bool = True
    use_search_grounding: bool = False
    use_tools: bool = False
    report_synthesis: bool = False
    input_usd_per_million: float = 0.25
    output_usd_per_million: float = 1.50


class JevModelConfig(BaseModel):
    preferred_decision_provider: str = "local_kev"
    cloud_fallback_provider: str = "openrouter"
    cloud_fallback_model: str = "google/gemini-3.1-flash-lite"
    share_cloud_budget: bool = True
    # Pre-reserve this many decision steps against the shared cloud ledger when
    # falling back to OpenRouter (actual Jev calls are made by the child process).
    cloud_decision_input_tokens_per_step: int = 2000
    cloud_decision_output_tokens_per_step: int = 400

    @model_validator(mode="after")
    def validate_providers(self) -> JevModelConfig:
        if self.preferred_decision_provider not in {"local_kev", "openrouter"}:
            raise ValueError("preferred_decision_provider must be local_kev or openrouter")
        if self.cloud_fallback_model != "google/gemini-3.1-flash-lite":
            raise ValueError(
                "Jev cloud fallback must stay on google/gemini-3.1-flash-lite "
                "to share the central quality budget"
            )
        return self


class ModelsConfig(BaseModel):
    mode: ModelMode = ModelMode.LOCAL_ONLY
    local: LocalModelConfig = Field(default_factory=LocalModelConfig)
    cloud_quality: CloudQualityConfig = Field(default_factory=CloudQualityConfig)
    jev: JevModelConfig = Field(default_factory=JevModelConfig)


class PublishingConfig(BaseModel):
    mode: str = "open_and_copy"
    manual_submission_required: bool = True
    auto_publish_enabled: bool = False
    duplicate_thread_block: bool = True
    require_approval: bool = True
    allow_round_robin_assignment: bool = False
    allow_bulk_publish: bool = False

    @model_validator(mode="after")
    def enforce_manual(self) -> PublishingConfig:
        if self.auto_publish_enabled:
            raise ValueError("auto_publish_enabled must remain false in v1")
        if self.allow_bulk_publish:
            raise ValueError("allow_bulk_publish must remain false in v1")
        if self.allow_round_robin_assignment:
            raise ValueError("allow_round_robin_assignment must remain false in v1")
        if not self.manual_submission_required:
            raise ValueError("manual_submission_required must remain true in v1")
        return self


class RetentionConfig(BaseModel):
    raw_artifact_days: int = 90
    keep_aggregate_metrics: bool = True


class AppConfig(BaseModel):
    app: AppMeta = Field(default_factory=AppMeta)
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    campaigns: list[CampaignDef] = Field(default_factory=list)
    integrations: IntegrationsConfig = Field(default_factory=IntegrationsConfig)
    reddit: RedditGateConfig = Field(default_factory=RedditGateConfig)
    instagram: InstagramConfig = Field(default_factory=InstagramConfig)
    youtube: YouTubeConfig = Field(default_factory=YouTubeConfig)
    models: ModelsConfig = Field(default_factory=ModelsConfig)
    publishing: PublishingConfig = Field(default_factory=PublishingConfig)
    retention: RetentionConfig = Field(default_factory=RetentionConfig)

    def redacted_dict(self) -> dict[str, Any]:
        """Safe snapshot for run records (no secrets)."""
        return self.model_dump(mode="json")
