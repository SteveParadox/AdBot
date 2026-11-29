"""Version-one model, memory and evaluation integration contracts."""
from dataclasses import dataclass
from typing import Literal, Protocol
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

VERSION = 1
DIMENSIONS = frozenset({'tokens', 'model_requests', 'search_requests', 'browser_operations',
                        'tool_calls', 'document_bytes', 'cost_microusd'})
PROFILES = ('economy', 'balanced', 'performance', 'maximum_quality', 'local_only', 'cloud_only', 'custom')


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, allow_inf_nan=False, hide_input_in_errors=True)


class ModelDescriptor(Contract):
    id: str = Field(pattern=r'^[a-zA-Z0-9_.:/-]{1,120}$')
    provider_index: int = Field(ge=0, le=30)
    context_tokens: int = Field(32768, ge=512, le=10000000)
    capabilities: frozenset[Literal['text', 'json', 'strict_json', 'vision', 'tools', 'embeddings',
                                   'stream', 'audio', 'video', 'document']] = frozenset({'text', 'json'})
    quality: float = Field(.5, ge=0, le=1)
    latency_ms: float = Field(1000, gt=0, le=3600000)
    input_microusd_per_token: int | None = Field(None, ge=0, le=1000000)
    output_microusd_per_token: int | None = Field(None, ge=0, le=1000000)
    enabled: bool = True
    reasoning: tuple[Literal['low', 'medium', 'high'], ...] = ()
    tasks: tuple[str, ...] = Field((), max_length=40)


class WorkspacePolicy(Contract):
    profile: Literal['economy', 'balanced', 'performance', 'maximum_quality', 'local_only', 'cloud_only', 'custom'] = 'balanced'
    intelligence_profile: Literal['lightweight', 'technical_research', 'deep_research', 'academic_research',
        'document_analysis', 'software_engineering', 'data_analysis', 'fact_verification', 'collaborative_research'] | None = None
    allowed_models: tuple[str, ...] = Field((), max_length=32)
    denied_tools: tuple[str, ...] = Field((), max_length=100)
    allowed_tools: tuple[str, ...] = Field((), max_length=100)
    local_only: bool = False
    revoked: bool = False
    daily_limits: dict[str, StrictInt] = Field(default_factory=dict)
    task_limits: dict[str, StrictInt] = Field(default_factory=dict)
    model_daily_limits: dict[str, dict[str, StrictInt]] = Field(default_factory=dict)
    concurrency: int = Field(4, ge=1, le=64)
    cache_enabled: bool = True
    cache_ttl_seconds: int = Field(300, ge=0, le=3600)
    document_retention_days: int = Field(30, ge=1, le=365)
    custom_weights: tuple[float, float, float] = (.4, .3, .3)

    @model_validator(mode='after')
    def limits(self):
        for values in [self.daily_limits, self.task_limits, *self.model_daily_limits.values()]:
            if set(values) - DIMENSIONS or any(type(v) is not int or v < 0 or v > 10**15 for v in values.values()):
                raise ValueError('Invalid budget dimension or limit')
        if (len(self.model_daily_limits) > 32 or len(self.custom_weights) != 3
                or any(w < 0 or w > 1 for w in self.custom_weights) or abs(sum(self.custom_weights)-1) > .0001):
            raise ValueError('Invalid model limits or routing weights')
        return self


class PolicyUpdate(Contract):
    expected_revision: int = Field(ge=0)
    policy: WorkspacePolicy


@dataclass(frozen=True)
class ExecutionIdentity:
    owner: str
    task_id: str = ''
    trace_id: str = ''
    lease_token: str = ''
    api_key: bool = True
    credential_id: str = ''
    expires_at: float = 0
    role: str = 'operator'


class UnsupportedCapability(RuntimeError):
    pass


class AuthorizationDenied(RuntimeError):
    pass


class ResourceExhausted(RuntimeError):
    pass


class EmbeddingAdapter(Protocol):
    space_id: str
    dimensions: int
    async def embed(self, texts: list[str], identity: ExecutionIdentity) -> list[list[float]]: ...


class ModelAdapter(Protocol):
    version: int
    capabilities: frozenset[str]
    async def generate(self, kind, payload, schema, account, **kwargs): ...


class EvaluationSink(Protocol):
    def record(self, owner: str, task_id: str, metrics: dict[str, float], fixture_revision: str): ...


class MemoryRetriever(Protocol):
    def retrieve(self, identity: ExecutionIdentity, query: str, max_tokens: int) -> list[dict]: ...
