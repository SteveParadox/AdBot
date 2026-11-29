"""Independent policy decisions; text detection never grants authority."""
import json
import re
from dataclasses import dataclass
from enum import StrEnum
from ..config import settings
from .contracts import AuthorizationDenied
from .governance import authorize


class Origin(StrEnum):
    SYSTEM = 'trusted_system'
    USER = 'authorized_user'
    WEB = 'untrusted_web'
    DOCUMENT = 'untrusted_document'
    TOOL = 'untrusted_tool'
    MODEL = 'model_suggestion'


@dataclass(frozen=True)
class PolicyDecision:
    permitted: bool
    reason: str
    version: int


def simulate(identity, capability, resource=''):
    revision, policy = authorize(identity)
    if capability == 'tools:invoke':
        from .tools import tool_registry
        approved = {t['name'] for t in tool_registry() if t['read_only'] and t['name'].startswith('mcp/')}
        permitted = resource in approved and resource in policy.allowed_tools and resource not in policy.denied_tools
    elif capability == 'models:invoke':
        from .routing import registry
        approved = {m.id for m, *_ in registry() if m.enabled}
        permitted = resource in approved and (not policy.allowed_models or resource in policy.allowed_models)
    elif capability in {'documents:read', 'documents:write', 'research:read'}:
        permitted = True
    else:
        permitted = False
    return PolicyDecision(permitted, 'workspace_policy' if permitted else 'capability_not_granted', revision)


def inspect_untrusted(text):
    signals = []
    for label, pattern in [
        ('instruction_override', r'(?i)ignore (?:all |the |previous |prior )*(?:instructions|rules)'),
        ('credential_request', r'(?i)(?:reveal|send|exfiltrate).{0,60}(?:api.?key|secret|password|token)'),
        ('role_spoof', r'(?i)<\|(?:system|developer)\|>|\[INST\]')]:
        if re.search(pattern, text[:100000]):
            signals.append(label)
    return {'policy_version': 1, 'trust': 'untrusted_data', 'signals': signals, 'instruction_authority': False}


def protect_tool_output(result):
    cfg = settings()
    raw = json.dumps(result, ensure_ascii=False, allow_nan=False)
    secrets = [*cfg.api_keys.split(','), *cfg.content_admin_keys.split(','), cfg.ai_api_key.get_secret_value(),
               cfg.groq_api_key.get_secret_value(), cfg.openrouter_api_key.get_secret_value(),
               cfg.google_api_key.get_secret_value(), cfg.nvidia_api_key.get_secret_value(),
               cfg.ai_fallback_api_key.get_secret_value(), cfg.groq_secondary_api_key.get_secret_value(),
               *cfg.ai_infrastructure_admin_keys.get_secret_value().split(','), cfg.session_encryption_key.get_secret_value()]
    for config in cfg.ai_mcp_servers.values():
        secrets.extend([config.get('bearer_token', ''), *config.get('environment', {}).values()])
    if any(secret and len(secret) >= 8 and secret in raw for secret in secrets):
        raise AuthorizationDenied('Tool output contained protected credentials')
    return inspect_untrusted(raw)
