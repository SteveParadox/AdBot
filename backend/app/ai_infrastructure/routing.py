"""Explainable deterministic routing over operator-configured native endpoints."""
import time
from sqlalchemy import select
from ..config import settings
from ..db import ProviderQuota, Session
from ..provider_quota import identity as quota_identity
from .contracts import ModelDescriptor, ResourceExhausted, UnsupportedCapability
from .governance import authorize
from .tables import Event

NATIVE_CAPABILITIES = frozenset({'text', 'json', 'strict_json', 'vision'})


def registry():
    cfg = settings()
    endpoints = cfg.model_providers()
    names = cfg.ai_provider_order.split(',') if cfg.ai_provider_order else [cfg.ai_provider, 'local']
    configured = [ModelDescriptor.model_validate(item) for item in cfg.ai_model_catalog]
    if len({m.id for m in configured}) != len(configured) or len({m.provider_index for m in configured}) != len(configured):
        raise ValueError('Model IDs and provider indices must be unique')
    if any(m.provider_index >= len(endpoints) for m in configured):
        raise ValueError('Model catalog references an unconfigured native provider')
    by_index = {m.provider_index: m for m in configured}
    result = []
    for index, (_, _, model) in enumerate(endpoints):
        local = cfg.model_provider_is_local(index)
        vision = cfg.supports_vision(names[index], model, native=local and cfg.ai_ollama_native)
        descriptor = by_index.get(index) or ModelDescriptor(
            id='native/' + names[index], provider_index=index,
            context_tokens=cfg.ai_context_windows.get(names[index], cfg.ai_context_windows.get(model,
                cfg.ollama_context_for(model) if local and cfg.ai_ollama_native else 32768)),
            input_microusd_per_token=0 if local else None,
            output_microusd_per_token=0 if local else None,
            capabilities=frozenset({'text', 'json'} | ({'vision'} if vision else set())))
        if descriptor.capabilities - NATIVE_CAPABILITIES:
            raise UnsupportedCapability('Native JSON adapter cannot advertise tools, streaming or other modalities')
        if 'vision' in descriptor.capabilities and not vision:
            raise UnsupportedCapability('Vision requires an explicitly supported native model configuration')
        result.append((descriptor, names[index], model, local))
    return result


def health(identity, model_id, session=None):
    if session is None:
        with Session() as own:
            return health(identity, model_id, own)
    outcomes = list(session.scalars(select(Event).where(
        Event.owner == identity.owner, Event.model_id == model_id, Event.kind == 'model',
        Event.status.in_(['success', 'failure']), Event.created_at > time.time()-3600
    ).order_by(Event.created_at.desc(), Event.id).limit(40)))
    consecutive = 0
    for outcome in outcomes:
        if outcome.status == 'success':
            break
        consecutive += 1
    until = outcomes[0].created_at + min(120, 10*2**min(4, consecutive-3)) if consecutive >= 3 else 0
    successes = [item for item in outcomes if item.status == 'success']
    latency = sum(item.metrics.get('latency_ms', 0) for item in successes) / max(1, len(successes))
    return {'samples': len(outcomes), 'success_rate': len(successes)/len(outcomes) if outcomes else 1,
            'latency_ms': latency or None, 'circuit_until': until, 'available': until <= time.time()}


def rank(identity, kind, input_tokens, output_tokens, *, vision=False, include_quota=True):
    revision, policy = authorize(identity)
    weights = {'economy': (.75, .2, .05), 'balanced': (.35, .3, .35), 'performance': (.15, .65, .2),
               'maximum_quality': (.05, .05, .9)}.get(policy.profile, policy.custom_weights)
    complex_task = any(word in kind for word in ('verify', 'synthesis', 'plan', 'contradiction'))
    candidates, rejected = [], []
    cfg = settings()
    endpoints = cfg.model_providers()
    for model, _provider, _name, local in registry():
        reason = None
        if not model.enabled:
            reason = 'disabled'
        elif model.tasks and kind not in model.tasks:
            reason = 'task_profile'
        elif policy.allowed_models and model.id not in policy.allowed_models:
            reason = 'model_permission'
        elif ((policy.local_only or policy.profile == 'local_only') and not local
              or policy.profile == 'cloud_only' and local):
            reason = 'data_policy'
        elif vision and 'vision' not in model.capabilities:
            reason = 'vision_unsupported'
        elif 'json' not in model.capabilities:
            reason = 'json_unsupported'
        elif input_tokens + output_tokens > model.context_tokens:
            reason = 'context_window'
        elif model.input_microusd_per_token is None or model.output_microusd_per_token is None:
            reason = 'unknown_price'
        state = health(identity, model.id)
        if not state['available']:
            reason = reason or 'circuit_open'
        base, secret, _ = endpoints[model.provider_index]
        with Session() as session:
            quota = session.get(ProviderQuota, quota_identity(base, secret.get_secret_value()))
            if include_quota and quota and (quota.cooldown_until > time.time() or quota.window == int(time.time()//60) and (
                cfg.ai_provider_rpm and quota.requests >= cfg.ai_provider_rpm
                or cfg.ai_provider_tpm and quota.tokens + input_tokens + output_tokens > cfg.ai_provider_tpm)):
                reason = reason or 'provider_quota'
        if reason:
            rejected.append({'id': model.id, 'reason': reason})
            continue
        cost = input_tokens * model.input_microusd_per_token + output_tokens * model.output_microusd_per_token
        latency = state['latency_ms'] or model.latency_ms
        quality = model.quality * state['success_rate']
        score = (weights[0]*cost/max(1, cost+10000) + weights[1]*latency/(latency+1000)
                 + weights[2]*(1-quality)*(1.5 if complex_task else 1))
        candidates.append((score, model.id, model, cost, state))
    candidates.sort(key=lambda item: (item[0], item[1]))
    if not candidates:
        raise ResourceExhausted('No model satisfies capabilities, context, price, quota, health and authorization policy')
    return {'revision': revision, 'profile': policy.profile, 'classifier': 'deterministic-task-kind-v1',
            'ordered': [{'id': m.id, 'provider_index': m.provider_index, 'score': round(score, 6),
                         'estimated_cost_microusd': cost, 'context_tokens': m.context_tokens,
                         'timeout_seconds': min(cfg.ai_timeout_seconds, max(3, (s['latency_ms'] or m.latency_ms)/1000*3+2)),
                         'quality_hint': m.quality} for score, _, m, cost, s in candidates], 'rejected': rejected}
