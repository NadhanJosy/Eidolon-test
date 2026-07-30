from __future__ import annotations

import re
from datetime import timedelta
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATABASE_URL = "postgresql+asyncpg://eidolon:eidolon_dev_password@localhost:5432/eidolon"
DEFAULT_JWT_SECRET = "change-me-in-real-env-use-32-plus-bytes"
MIN_JWT_SECRET_BYTES = 32
MAX_JWT_SECRET_BYTES = 4096
WEAK_JWT_SECRET_MARKERS = ("change-me", "changeme", "replace-me", "replace_this")
MODEL_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:-]{0,199}$")


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "Eidolon"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    web_origin: str = "http://localhost:3000"
    cors_origins: str = ""
    enable_debug_routes: bool = False

    database_url: str = DEFAULT_DATABASE_URL
    database_pool_size: int = 5
    database_max_overflow: int = 0
    database_pool_timeout_seconds: int = 30
    database_pool_recycle_seconds: int = 300

    jwt_secret: SecretStr = SecretStr(DEFAULT_JWT_SECRET)
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 30
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: str = "lax"
    login_max_attempts: int = 5
    login_attempt_window_seconds: int = 900
    login_block_seconds: int = 900
    registration_max_attempts: int = 5
    registration_attempt_window_seconds: int = 900
    registration_block_seconds: int = 900
    registration_policy: str = "open"

    llm_provider: str = "groq"
    llm_temperature: float = 0.8
    llm_max_output_tokens: int = 1200
    llm_timeout_seconds: float = 45.0
    llm_context_budget_tokens: int = 8000
    llm_max_retries: int = 2
    llm_retry_base_seconds: float = 0.5
    llm_fallback_provider: str | None = None
    llm_fallback_model: str | None = None
    llm_fallback_chain: str = ""
    llm_routing_policy: str = "balanced"
    llm_conversation_target: str | None = None
    llm_planning_target: str | None = None
    llm_memory_target: str | None = None
    llm_summarization_target: str | None = None
    llm_classification_target: str | None = None
    llm_repair_target: str | None = None
    llm_max_concurrency: int = 4
    llm_queue_timeout_seconds: float = 5.0
    llm_circuit_failure_threshold: int = 3
    llm_circuit_cooldown_seconds: int = 30
    cognition_mode: str = "selective"
    cognition_max_output_tokens: int = 700
    free_tier_governor_mode: str = "disabled"
    free_tier_daily_provider_requests: int = 0
    free_tier_daily_input_tokens: int = 0
    free_tier_daily_output_tokens: int = 0
    free_tier_user_daily_interactive_turns: int = 0
    free_tier_user_concurrent_generations: int = 1
    free_tier_interactive_request_reserve: int = 0
    free_tier_interactive_input_token_reserve: int = 0
    free_tier_interactive_output_token_reserve: int = 0
    free_tier_repair_request_reserve: int = 0
    free_tier_repair_input_token_reserve: int = 0
    free_tier_repair_output_token_reserve: int = 0
    free_tier_memory_request_reserve: int = 0
    free_tier_memory_input_token_reserve: int = 0
    free_tier_memory_output_token_reserve: int = 0
    free_tier_reservation_ttl_seconds: int = 900
    free_tier_usage_retention_days: int = 3

    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_context_window_tokens: int = 32768

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    ollama_context_window_tokens: int = 8192

    embedding_provider: str = "local"
    embedding_model: str = "local-feature-v1"

    enable_scheduler: bool = True
    scheduler_interval_seconds: int = 60
    scheduler_job_limit: int = 10
    scheduler_max_retries: int = 3
    scheduler_retry_base_seconds: int = 30
    proactive_inactivity_hours: int = 24
    proactive_cooldown_hours: int = 24

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        if normalized.startswith("postgres://"):
            normalized = f"postgresql+asyncpg://{normalized.removeprefix('postgres://')}"
        elif normalized.startswith("postgresql://"):
            normalized = f"postgresql+asyncpg://{normalized.removeprefix('postgresql://')}"
        return _normalize_asyncpg_ssl_query(normalized)

    @model_validator(mode="after")
    def validate_runtime_settings(self) -> Settings:
        self.app_env = self.app_env.strip().lower()
        self.refresh_cookie_samesite = self.refresh_cookie_samesite.strip().lower()
        jwt_secret = self.jwt_secret.get_secret_value()
        jwt_secret_bytes = len(jwt_secret.encode("utf-8"))
        if not MIN_JWT_SECRET_BYTES <= jwt_secret_bytes <= MAX_JWT_SECRET_BYTES:
            raise ValueError(
                f"JWT_SECRET must be between {MIN_JWT_SECRET_BYTES} and "
                f"{MAX_JWT_SECRET_BYTES} UTF-8 bytes."
            )
        self.llm_provider = self.llm_provider.strip().lower()
        self.groq_base_url = _normalize_provider_base_url(
            self.groq_base_url,
            label="GROQ_BASE_URL",
            require_https=self.app_env not in {"development", "testing"},
        )
        self.ollama_base_url = _normalize_provider_base_url(
            self.ollama_base_url,
            label="OLLAMA_BASE_URL",
            require_https=False,
        )
        if self.llm_fallback_provider is not None:
            normalized_fallback = self.llm_fallback_provider.strip().lower()
            self.llm_fallback_provider = normalized_fallback or None
        if self.llm_fallback_model is not None:
            normalized_fallback_model = self.llm_fallback_model.strip()
            self.llm_fallback_model = normalized_fallback_model or None
        supported_providers = {"groq", "mock", "ollama"}
        if self.llm_provider not in supported_providers:
            raise ValueError("LLM_PROVIDER must be groq, mock, or ollama.")
        if (
            self.llm_fallback_provider is not None
            and self.llm_fallback_provider not in supported_providers
        ):
            raise ValueError("LLM_FALLBACK_PROVIDER must be groq, mock, or ollama.")
        if self.llm_provider == "groq" and not self.groq_signing_key:
            raise ValueError("GROQ_API_KEY is required when LLM_PROVIDER=groq.")
        if self.llm_fallback_provider == "groq" and not self.groq_signing_key:
            raise ValueError("GROQ_API_KEY is required when the fallback provider is groq.")
        if self.llm_provider != "mock" and self.llm_fallback_provider == "mock":
            raise ValueError("A live provider cannot fall back to generated mock text.")
        if self.llm_provider == "mock" and self.app_env not in {"development", "testing"}:
            raise ValueError("LLM_PROVIDER=mock is allowed only in development or testing.")
        self.llm_routing_policy = self.llm_routing_policy.strip().lower()
        if self.llm_routing_policy not in {"availability", "balanced", "economy", "quality"}:
            raise ValueError(
                "LLM_ROUTING_POLICY must be availability, balanced, economy, or quality."
            )
        task_targets = {
            "LLM_CONVERSATION_TARGET": self.llm_conversation_target,
            "LLM_PLANNING_TARGET": self.llm_planning_target,
            "LLM_MEMORY_TARGET": self.llm_memory_target,
            "LLM_SUMMARIZATION_TARGET": self.llm_summarization_target,
            "LLM_CLASSIFICATION_TARGET": self.llm_classification_target,
            "LLM_REPAIR_TARGET": self.llm_repair_target,
        }
        normalized_targets: dict[str, str | None] = {}
        for label, target in task_targets.items():
            normalized_targets[label] = _normalize_model_target(
                target,
                label=label,
                supported_providers=supported_providers,
            )
        self.llm_conversation_target = normalized_targets["LLM_CONVERSATION_TARGET"]
        self.llm_planning_target = normalized_targets["LLM_PLANNING_TARGET"]
        self.llm_memory_target = normalized_targets["LLM_MEMORY_TARGET"]
        self.llm_summarization_target = normalized_targets["LLM_SUMMARIZATION_TARGET"]
        self.llm_classification_target = normalized_targets["LLM_CLASSIFICATION_TARGET"]
        self.llm_repair_target = normalized_targets["LLM_REPAIR_TARGET"]
        fallback_targets = _normalize_model_target_chain(
            self.llm_fallback_chain,
            supported_providers=supported_providers,
        )
        self.llm_fallback_chain = ",".join(fallback_targets)
        if fallback_targets and (
            self.llm_fallback_provider is not None or self.llm_fallback_model is not None
        ):
            raise ValueError(
                "LLM_FALLBACK_CHAIN cannot be combined with legacy fallback provider/model "
                "settings."
            )
        live_targets = tuple(
            target for target in (*normalized_targets.values(), *fallback_targets) if target
        )
        if self.app_env not in {"development", "testing"} and any(
            not target.startswith("groq:") for target in live_targets
        ):
            raise ValueError("Production LLM task and fallback targets must use groq.")
        if any(target.startswith("mock:") for target in live_targets) and self.app_env not in {
            "development",
            "testing",
        }:
            raise ValueError("Mock model targets are allowed only in development or testing.")
        if self.llm_provider != "mock" and any(
            target.startswith("mock:") for target in fallback_targets
        ):
            raise ValueError("A live provider cannot fall back to generated mock text.")
        uses_groq_target = any(target.startswith("groq:") for target in live_targets)
        if uses_groq_target and not self.groq_signing_key:
            raise ValueError("GROQ_API_KEY is required for every configured Groq model target.")
        if not 0 < self.llm_temperature <= 2:
            raise ValueError("LLM_TEMPERATURE must be greater than 0 and at most 2.")
        if not 1 <= self.llm_max_output_tokens <= 32768:
            raise ValueError("LLM_MAX_OUTPUT_TOKENS must be between 1 and 32768.")
        if not 1 <= self.llm_timeout_seconds <= 300:
            raise ValueError("LLM_TIMEOUT_SECONDS must be between 1 and 300.")
        if not 1024 <= self.llm_context_budget_tokens <= 120000:
            raise ValueError("LLM_CONTEXT_BUDGET_TOKENS must be between 1024 and 120000.")
        if not 0 <= self.llm_max_retries <= 5:
            raise ValueError("LLM_MAX_RETRIES must be between 0 and 5.")
        if not 0.05 <= self.llm_retry_base_seconds <= 10:
            raise ValueError("LLM_RETRY_BASE_SECONDS must be between 0.05 and 10.")
        if not 1 <= self.llm_max_concurrency <= 64:
            raise ValueError("LLM_MAX_CONCURRENCY must be between 1 and 64.")
        if not 0.1 <= self.llm_queue_timeout_seconds <= 60:
            raise ValueError("LLM_QUEUE_TIMEOUT_SECONDS must be between 0.1 and 60.")
        if not 1 <= self.llm_circuit_failure_threshold <= 20:
            raise ValueError("LLM_CIRCUIT_FAILURE_THRESHOLD must be between 1 and 20.")
        if not 5 <= self.llm_circuit_cooldown_seconds <= 3600:
            raise ValueError("LLM_CIRCUIT_COOLDOWN_SECONDS must be between 5 and 3600.")
        if not self.groq_model.strip():
            raise ValueError("GROQ_MODEL cannot be empty.")
        if not self.ollama_model.strip():
            raise ValueError("OLLAMA_MODEL cannot be empty.")
        if not 2048 <= self.groq_context_window_tokens <= 1_000_000:
            raise ValueError("GROQ_CONTEXT_WINDOW_TOKENS must be between 2048 and 1000000.")
        if not 2048 <= self.ollama_context_window_tokens <= 1_000_000:
            raise ValueError("OLLAMA_CONTEXT_WINDOW_TOKENS must be between 2048 and 1000000.")
        self.embedding_provider = self.embedding_provider.strip().lower()
        self.embedding_model = self.embedding_model.strip()
        if self.embedding_provider != "local":
            raise ValueError(
                "EMBEDDING_PROVIDER must remain local until another reviewed adapter is enabled."
            )
        if self.embedding_model != "local-feature-v1":
            raise ValueError("EMBEDDING_MODEL must be local-feature-v1.")
        self.cognition_mode = self.cognition_mode.strip().lower()
        if self.cognition_mode not in {"off", "selective", "all"}:
            raise ValueError("COGNITION_MODE must be off, selective, or all.")
        if not 128 <= self.cognition_max_output_tokens <= 2000:
            raise ValueError("COGNITION_MAX_OUTPUT_TOKENS must be between 128 and 2000.")
        self.free_tier_governor_mode = (
            self.free_tier_governor_mode.strip()
            .lower()
            .replace(
                "-",
                "_",
            )
        )
        if self.free_tier_governor_mode not in {"disabled", "observe_only", "enforced"}:
            raise ValueError("FREE_TIER_GOVERNOR_MODE must be disabled, observe-only, or enforced.")
        free_tier_ceilings = {
            "FREE_TIER_DAILY_PROVIDER_REQUESTS": self.free_tier_daily_provider_requests,
            "FREE_TIER_DAILY_INPUT_TOKENS": self.free_tier_daily_input_tokens,
            "FREE_TIER_DAILY_OUTPUT_TOKENS": self.free_tier_daily_output_tokens,
            "FREE_TIER_USER_DAILY_INTERACTIVE_TURNS": (self.free_tier_user_daily_interactive_turns),
        }
        for label, value in free_tier_ceilings.items():
            if not 0 <= value <= 2_000_000_000:
                raise ValueError(f"{label} must be between 0 and 2000000000.")
        if self.free_tier_governor_mode == "enforced":
            missing = [label for label, value in free_tier_ceilings.items() if value == 0]
            if missing:
                raise ValueError(
                    "Enforced free-tier governance requires positive hard ceilings for "
                    + ", ".join(missing)
                    + "."
                )
        if not 1 <= self.free_tier_user_concurrent_generations <= 16:
            raise ValueError("FREE_TIER_USER_CONCURRENT_GENERATIONS must be between 1 and 16.")
        if not 60 <= self.free_tier_reservation_ttl_seconds <= 3600:
            raise ValueError("FREE_TIER_RESERVATION_TTL_SECONDS must be between 60 and 3600.")
        if self.free_tier_reservation_ttl_seconds < self.llm_timeout_seconds:
            raise ValueError(
                "FREE_TIER_RESERVATION_TTL_SECONDS must not be shorter than LLM_TIMEOUT_SECONDS."
            )
        if not 2 <= self.free_tier_usage_retention_days <= 31:
            raise ValueError("FREE_TIER_USAGE_RETENTION_DAYS must be between 2 and 31.")
        request_reserves = (
            self.free_tier_interactive_request_reserve,
            self.free_tier_repair_request_reserve,
            self.free_tier_memory_request_reserve,
        )
        input_reserves = (
            self.free_tier_interactive_input_token_reserve,
            self.free_tier_repair_input_token_reserve,
            self.free_tier_memory_input_token_reserve,
        )
        output_reserves = (
            self.free_tier_interactive_output_token_reserve,
            self.free_tier_repair_output_token_reserve,
            self.free_tier_memory_output_token_reserve,
        )
        for label, reserves, ceiling in (
            (
                "request",
                request_reserves,
                self.free_tier_daily_provider_requests,
            ),
            ("input-token", input_reserves, self.free_tier_daily_input_tokens),
            ("output-token", output_reserves, self.free_tier_daily_output_tokens),
        ):
            if any(not 0 <= value <= 2_000_000_000 for value in reserves):
                raise ValueError(f"Free-tier {label} reserves must be between 0 and 2000000000.")
            if ceiling > 0 and sum(reserves) >= ceiling:
                raise ValueError(
                    f"Combined free-tier {label} reserves must be below the hard ceiling."
                )
        if self.app_env not in {"development", "testing"}:
            normalized_secret = jwt_secret.casefold()
            if jwt_secret == DEFAULT_JWT_SECRET or any(
                marker in normalized_secret for marker in WEAK_JWT_SECRET_MARKERS
            ):
                raise ValueError(
                    "JWT_SECRET must be replaced with a private random value outside "
                    "development/testing."
                )
            if len(set(jwt_secret)) < 8:
                raise ValueError(
                    "JWT_SECRET must have sufficient character diversity outside "
                    "development/testing."
                )
        if self.scheduler_interval_seconds < 5:
            raise ValueError("SCHEDULER_INTERVAL_SECONDS must be at least 5.")
        if self.scheduler_interval_seconds > 3600:
            raise ValueError("SCHEDULER_INTERVAL_SECONDS must be at most 3600.")
        if self.scheduler_job_limit < 1:
            raise ValueError("SCHEDULER_JOB_LIMIT must be at least 1.")
        if self.scheduler_job_limit > 100:
            raise ValueError("SCHEDULER_JOB_LIMIT must be at most 100.")
        if not 0 <= self.scheduler_max_retries <= 10:
            raise ValueError("SCHEDULER_MAX_RETRIES must be between 0 and 10.")
        if not 5 <= self.scheduler_retry_base_seconds <= 3600:
            raise ValueError("SCHEDULER_RETRY_BASE_SECONDS must be between 5 and 3600.")
        if self.proactive_inactivity_hours < 1:
            raise ValueError("PROACTIVE_INACTIVITY_HOURS must be at least 1.")
        if self.proactive_cooldown_hours < 1:
            raise ValueError("PROACTIVE_COOLDOWN_HOURS must be at least 1.")
        if self.jwt_refresh_token_expire_days < 1:
            raise ValueError("JWT_REFRESH_TOKEN_EXPIRE_DAYS must be at least 1.")
        if not 1 <= self.jwt_access_token_expire_minutes <= 1440:
            raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be between 1 and 1440.")
        if self.refresh_cookie_samesite not in {"lax", "strict", "none"}:
            raise ValueError("REFRESH_COOKIE_SAMESITE must be lax, strict, or none.")
        if self.refresh_cookie_samesite == "none" and not self.refresh_cookie_secure:
            raise ValueError("REFRESH_COOKIE_SECURE must be true when SameSite is none.")
        if self.app_env not in {"development", "testing"} and not self.refresh_cookie_secure:
            raise ValueError("REFRESH_COOKIE_SECURE must be true outside development/testing.")
        if self.app_env not in {"development", "testing"}:
            if self.database_url == DEFAULT_DATABASE_URL:
                raise ValueError("DATABASE_URL must be set explicitly outside development/testing.")
            database = urlsplit(self.database_url)
            if (
                database.scheme != "postgresql+asyncpg"
                or not database.hostname
                or database.path in {"", "/"}
            ):
                raise ValueError(
                    "DATABASE_URL must be a PostgreSQL URL using the asyncpg driver outside "
                    "development/testing."
                )
            if self.llm_provider != "groq":
                raise ValueError("LLM_PROVIDER must be groq outside development/testing.")
            if not self.groq_signing_key:
                raise ValueError("GROQ_API_KEY is required outside development/testing.")
            origins = self.allowed_origins
            if not origins or "*" in origins:
                raise ValueError("An explicit WEB_ORIGIN or CORS_ORIGINS value is required.")
            if any(not _is_secure_origin(origin) for origin in origins):
                raise ValueError("Production browser origins must use HTTPS and contain no path.")
        if not 1 <= self.database_pool_size <= 20:
            raise ValueError("DATABASE_POOL_SIZE must be between 1 and 20.")
        if not 0 <= self.database_max_overflow <= 20:
            raise ValueError("DATABASE_MAX_OVERFLOW must be between 0 and 20.")
        if not 1 <= self.database_pool_timeout_seconds <= 120:
            raise ValueError("DATABASE_POOL_TIMEOUT_SECONDS must be between 1 and 120.")
        if not 30 <= self.database_pool_recycle_seconds <= 3600:
            raise ValueError("DATABASE_POOL_RECYCLE_SECONDS must be between 30 and 3600.")
        if not 3 <= self.login_max_attempts <= 20:
            raise ValueError("LOGIN_MAX_ATTEMPTS must be between 3 and 20.")
        if not 60 <= self.login_attempt_window_seconds <= 86400:
            raise ValueError("LOGIN_ATTEMPT_WINDOW_SECONDS must be between 60 and 86400.")
        if not 60 <= self.login_block_seconds <= 86400:
            raise ValueError("LOGIN_BLOCK_SECONDS must be between 60 and 86400.")
        if not 1 <= self.registration_max_attempts <= 20:
            raise ValueError("REGISTRATION_MAX_ATTEMPTS must be between 1 and 20.")
        if not 60 <= self.registration_attempt_window_seconds <= 86400:
            raise ValueError("REGISTRATION_ATTEMPT_WINDOW_SECONDS must be between 60 and 86400.")
        if not 60 <= self.registration_block_seconds <= 86400:
            raise ValueError("REGISTRATION_BLOCK_SECONDS must be between 60 and 86400.")
        self.registration_policy = self.registration_policy.strip().lower().replace("-", "_")
        if self.registration_policy not in {"open", "closed", "single_owner"}:
            raise ValueError("REGISTRATION_POLICY must be open, closed, or single-owner.")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        origins = [_normalize_origin(self.web_origin)]
        origins.extend(_normalize_origin(origin) for origin in self.cors_origins.split(","))
        origins = [origin for origin in origins if origin]
        return sorted(set(origins))

    @property
    def debug_routes_available(self) -> bool:
        return self.enable_debug_routes or self.app_env in {"development", "testing"}

    @property
    def refresh_token_lifetime(self) -> timedelta:
        return timedelta(days=self.jwt_refresh_token_expire_days)

    @property
    def refresh_cookie_max_age_seconds(self) -> int:
        return int(self.refresh_token_lifetime.total_seconds())

    @property
    def jwt_signing_key(self) -> str:
        return self.jwt_secret.get_secret_value()

    @property
    def groq_signing_key(self) -> str:
        if self.groq_api_key is None:
            return ""
        return self.groq_api_key.get_secret_value().strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()


def _normalize_origin(origin: str) -> str:
    return origin.strip().rstrip("/")


def _normalize_asyncpg_ssl_query(database_url: str) -> str:
    parsed = urlsplit(database_url)
    query = parse_qsl(parsed.query, keep_blank_values=True)
    if not query:
        return database_url
    has_ssl = any(key == "ssl" for key, _ in query)
    normalized_query = [(key, value) for key, value in query if key != "sslmode"]
    if not has_ssl:
        normalized_query.extend(("ssl", value) for key, value in query if key == "sslmode")
    return urlunsplit((*parsed[:3], urlencode(normalized_query), parsed.fragment))


def _is_secure_origin(origin: str) -> bool:
    parsed = urlsplit(origin)
    return (
        parsed.scheme == "https"
        and bool(parsed.netloc)
        and parsed.path in {"", "/"}
        and not parsed.query
        and not parsed.fragment
    )


def _normalize_model_target(
    value: str | None,
    *,
    label: str,
    supported_providers: set[str],
) -> str | None:
    if value is None or not value.strip():
        return None
    normalized = value.strip()
    provider, separator, model = normalized.partition(":")
    provider = provider.strip().lower()
    model = model.strip()
    if (
        separator != ":"
        or provider not in supported_providers
        or not MODEL_TARGET_RE.fullmatch(model)
    ):
        raise ValueError(f"{label} must use provider:model with provider groq, mock, or ollama.")
    return f"{provider}:{model}"


def _normalize_model_target_chain(
    value: str,
    *,
    supported_providers: set[str],
) -> tuple[str, ...]:
    if not value.strip():
        return ()
    targets: list[str] = []
    for index, item in enumerate(value.split(","), start=1):
        target = _normalize_model_target(
            item,
            label=f"LLM_FALLBACK_CHAIN item {index}",
            supported_providers=supported_providers,
        )
        if target is not None and target not in targets:
            targets.append(target)
    if len(targets) > 4:
        raise ValueError("LLM_FALLBACK_CHAIN supports at most four unique targets.")
    return tuple(targets)


def _normalize_provider_base_url(
    value: str,
    *,
    label: str,
    require_https: bool,
) -> str:
    normalized = value.strip().rstrip("/")
    parsed = urlsplit(normalized)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or len(normalized) > 1000
    ):
        raise ValueError(f"{label} must be an HTTP(S) origin/path without credentials or query.")
    if require_https and parsed.scheme != "https":
        raise ValueError(f"{label} must use HTTPS outside development/testing.")
    return normalized
