"""Optional OIDC resource-server validation with operator-pinned public keys."""
import hashlib
import re
import time
from dataclasses import asdict
import jwt
from sqlalchemy import event
from sqlalchemy.orm import Session as OrmSession
from ..config import settings
from ..db import Job
from .contracts import AuthorizationDenied, ExecutionIdentity


def credential_id(issuer, subject):
    return hashlib.sha256((issuer + '\x00' + subject).encode()).hexdigest()


def binding(identity):
    for issuer, configuration in settings().ai_oidc_issuers.items():
        for subject, member in configuration.get('subjects', {}).items():
            if credential_id(issuer, subject) == identity.credential_id:
                if (member.get('enabled') is not True or member.get('owner') != identity.owner
                        or member.get('role') not in {'reader', 'operator', 'admin'}):
                    raise AuthorizationDenied('OIDC membership revoked')
                if identity.task_id and member['role'] == 'reader':
                    raise AuthorizationDenied('OIDC execution permission revoked')
                return member
    raise AuthorizationDenied('OIDC membership no longer configured')


def validate(token):
    if len(token) > 16000:
        raise AuthorizationDenied('Invalid identity token')
    try:
        claims = jwt.decode(token, options={'verify_signature': False})
        issuer = claims.get('iss')
        config = settings().ai_oidc_issuers.get(issuer)
        if not config:
            raise AuthorizationDenied('Unapproved identity issuer')
        header = jwt.get_unverified_header(token)
        if (header.get('alg') != 'RS256' or not isinstance(header.get('kid'), str)
                or any(key in header for key in ('jku', 'jwk', 'x5u', 'crit'))):
            raise AuthorizationDenied('Unsupported identity token key or algorithm')
        keys = [key for key in config.get('jwks', {}).get('keys', [])
                if key.get('kid') == header['kid'] and key.get('kty') == 'RSA'
                and key.get('use', 'sig') == 'sig' and key.get('alg', 'RS256') == 'RS256']
        if len(keys) != 1:
            raise AuthorizationDenied('Identity signing key not pinned')
        public_key = jwt.PyJWK.from_dict(keys[0], algorithm='RS256').key
        if public_key.key_size < 2048:
            raise AuthorizationDenied('Identity signing key too small')
        verified = jwt.decode(token, public_key, algorithms=['RS256'], issuer=issuer, audience=config['audience'],
            options={'require': ['exp', 'iat', 'iss', 'aud', 'sub'], 'strict_aud': True})
        if (not isinstance(verified['sub'], str) or not verified['sub'] or verified['exp'] <= verified['iat']
                or verified['exp'] - verified['iat'] > settings().ai_oidc_max_session_seconds):
            raise AuthorizationDenied('Identity session exceeds operator lifetime')
        member = config.get('subjects', {}).get(verified['sub'], {})
        if not re.fullmatch(r'[0-9a-f]{64}', member.get('owner', '')):
            raise AuthorizationDenied('Identity workspace is not configured')
        identity = ExecutionIdentity(member['owner'], api_key=False,
            credential_id=credential_id(issuer, verified['sub']), expires_at=verified['exp'], role=member.get('role', ''))
        binding(identity)
        return identity
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        raise AuthorizationDenied('Invalid or expired identity token') from None


def check_current(identity):
    if identity.expires_at <= time.time():
        raise AuthorizationDenied('Identity session expired')
    return binding(identity)


@event.listens_for(OrmSession, 'before_flush')
def persist_execution_identity(session, _context, _instances):
    from .governance import identity_context
    identity = identity_context.get()
    if identity is None:
        return
    for row in session.new:
        if isinstance(row, Job) and row.owner == identity.owner:
            data = asdict(identity)
            data['task_id'], data['lease_token'] = '', ''
            row.snapshot = {**(row.snapshot or {}), 'ai_identity': data}
