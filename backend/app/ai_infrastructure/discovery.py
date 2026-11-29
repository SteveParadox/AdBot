"""Provider observations do not authorize new models or capabilities."""
import json
import re
import time
from urllib.parse import urlsplit
from ..concurrency import database_call
from ..config import settings
from ..db import transaction
from ..outbound import model_clients
from .contracts import UnsupportedCapability
from .governance import authorize, event, locked_workspace
from .prompts import latest
from .routing import registry
from .tables import Record


async def discover_models(identity, model_id):
    await database_call(authorize, identity)
    entry = next((entry for entry in registry() if entry[0].id == model_id), None)
    if not entry:
        raise ValueError('Unknown configured model')
    descriptor, _, configured_model, local = entry
    cfg = settings()
    providers = cfg.model_providers()
    base, key, _ = providers[descriptor.provider_index]
    if local and cfg.ai_ollama_native:
        parsed = urlsplit(base)
        endpoint = f'{parsed.scheme}://{parsed.netloc}/api/tags'
    else:
        endpoint = base.rstrip('/')+'/models'
    async with model_clients(providers, timeout=8, follow_redirects=False, trust_env=False) as clients:
        async with clients[descriptor.provider_index].stream('GET', endpoint,
            headers={'Authorization': 'Bearer '+key.get_secret_value()} if key.get_secret_value() else {}) as response:
            if response.status_code in {404, 405, 501}:
                raise UnsupportedCapability('Provider does not expose supported model discovery')
            response.raise_for_status()
            body = bytearray()
            async for part in response.aiter_bytes():
                body.extend(part)
                if len(body) > 1000000:
                    raise ValueError('Provider discovery response exceeds limit')
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError('Invalid provider discovery envelope')
    rows = data.get('models', []) if local and cfg.ai_ollama_native else data.get('data', [])
    if not isinstance(rows, list) or len(rows) > 5000:
        raise ValueError('Invalid provider model list')
    values = [row.get('id', row.get('name')) for row in rows if isinstance(row, dict)]
    observed = {v for v in values if isinstance(v, str) and re.fullmatch(r'[\w.:/-]{1,160}', v)}
    observation = {'configured_model_observed': configured_model in observed, 'observed_count': len(observed),
        'observed_at': time.time(), 'capabilities': sorted(descriptor.capabilities),
        'capability_authority': 'operator_and_native_adapter', 'automatic_registration': False}
    def persist():
        with transaction() as session:
            locked_workspace(session, identity.owner)
            authorize(identity, session)
            previous = latest(session, identity.owner, 'model_discovery', model_id)
            session.add(Record(owner=identity.owner, kind='model_discovery', name=model_id,
                version=previous.version+1 if previous else 1, value=observation))
            event(session, identity, 'model_discovery', 'success', descriptor.id, candidates=len(observed))
    await database_call(persist)
    return observation
