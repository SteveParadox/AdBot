"""Admission wrapper around the existing JSON transport, not a second orchestrator."""
import inspect
import json
from ..concurrency import database_call
from ..config import settings
from .contracts import AuthorizationDenied, ResourceExhausted, UnsupportedCapability
from .governance import authorize, identity_context, log_event, reserve_async, settle
from .routing import rank, registry


class NativeJSONAdapter:
    version = 1
    capabilities = frozenset({'text', 'json', 'configured_vision'})

    def __init__(self, client):
        self.client = client

    async def generate(self, kind, payload, schema, account, **kwargs):
        return await self.client.request(kind, payload, schema, account, **kwargs)

    async def stream(self, *args, **kwargs):
        raise UnsupportedCapability('The native JSON adapter does not implement token streaming')

    async def invoke_tools(self, *args, **kwargs):
        raise UnsupportedCapability('Tools require the authorized native registry')


async def execute(client, kind, payload, schema, account, image_path=None, timeout_cap_seconds=None, *, system_prompt=None):
    from .observability import span
    with span('gen_ai.inference'):
        return await _execute(client, kind, payload, schema, account, image_path, timeout_cap_seconds,
                              system_prompt=system_prompt)


async def _execute(client, kind, payload, schema, account, image_path=None, timeout_cap_seconds=None, *, system_prompt=None):
    from ..agent.model import ModelBudgetExceeded, ModelError
    if not settings().ai_infrastructure_enabled:
        return await client._request(kind, payload, schema, account, image_path, timeout_cap_seconds,
                                     system_prompt=system_prompt)
    identity = identity_context.get()
    if identity is None:
        raise ModelError('AI infrastructure requires an authenticated execution identity')
    try:
        input_bound = min(settings().ai_max_request_chars, len(json.dumps(payload, ensure_ascii=False).encode())) + 2048
        decision = await database_call(rank, identity, kind, input_bound, settings().ai_max_output_tokens,
                                       vision=image_path is not None)
        await database_call(log_event, identity, 'routing', 'selected', candidates=len(decision['ordered']))
        descriptors = {m.provider_index: m for m, *_ in registry()}
        order = [row['provider_index'] for row in decision['ordered']]
        timeouts = {row['provider_index']: row['timeout_seconds'] for row in decision['ordered']}
        pending = set()

        async def call_account(*args):
            result = account(*args)
            return await result if inspect.isawaitable(result) else result

        async def governed(prompt, completion, latency, is_reserve, previous):
            if is_reserve:
                try:
                    await database_call(authorize, identity)
                    model = descriptors[previous['provider_index']]
                    upper = max(prompt, previous.get('input_upper_bound', prompt))
                    current = await database_call(rank, identity, kind, prompt, completion, vision=image_path is not None, include_quota=False)
                    if model.provider_index not in [item['provider_index'] for item in current['ordered']]:
                        raise AuthorizationDenied('Routing permission changed before dispatch')
                    cost = upper*model.input_microusd_per_token + completion*model.output_microusd_per_token
                    receipt = await reserve_async(identity,
                        {'tokens': upper+completion, 'model_requests': 1, 'cost_microusd': cost}, model.id)
                except (ResourceExhausted, AuthorizationDenied) as exc:
                    raise ModelBudgetExceeded(str(exc)) from None
                pending.add(receipt)
                try:
                    native = await call_account(prompt, completion, latency, True, previous)
                except BaseException:
                    await database_call(settle, identity, receipt, None, dispatched=False)
                    pending.discard(receipt)
                    raise
                return {'native': native, 'receipt': receipt, 'model': model}
            model = previous['model']
            actual = {'tokens': prompt+completion, 'model_requests': 1,
                      'cost_microusd': prompt*model.input_microusd_per_token + completion*model.output_microusd_per_token}
            await database_call(settle, identity, previous['receipt'], actual if prompt or completion else None)
            pending.discard(previous['receipt'])
            await database_call(log_event, identity, 'usage', 'reported' if prompt or completion else 'uncertain',
                                model.id, tokens=prompt+completion, cost_microusd=actual['cost_microusd'], latency_ms=latency)
            return await call_account(prompt, completion, latency, False, previous['native'])

        try:
            result = await client._request(kind, payload, schema, governed, image_path, timeout_cap_seconds,
                system_prompt=system_prompt, _provider_indices=order, _descriptors=descriptors, _timeouts=timeouts)
            await database_call(authorize, identity)
            return result
        finally:
            for receipt in pending:
                await database_call(settle, identity, receipt, None)
    except (ResourceExhausted, AuthorizationDenied) as exc:
        raise ModelBudgetExceeded(str(exc)) from None


async def model_outcome(index, status, latency=0):
    identity = identity_context.get()
    if settings().ai_infrastructure_enabled and identity is not None:
        entry = next((m for m, *_ in registry() if m.provider_index == index), None)
        if entry:
            await database_call(log_event, identity, 'model', status, entry.id, latency_ms=latency)
