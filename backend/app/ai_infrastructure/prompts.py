"""Immutable reviewed prompt overlays and lossless context selection."""
import re
from dataclasses import dataclass
from pydantic import Field
from sqlalchemy import select
from ..db import Session, transaction
from .contracts import Contract, ResourceExhausted
from .governance import authorize, event, locked_workspace
from .tables import Record


class PromptInput(Contract):
    name: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    expected_version: int = Field(ge=0)
    template: str = Field(min_length=1, max_length=12000)
    parent_name: str | None = Field(None, pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    parent_version: int | None = Field(None, ge=1)
    review_note: str = Field(min_length=8, max_length=500)
    evaluation_revision: str = Field(min_length=1, max_length=120)


class SelectionInput(Contract):
    kind: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    prompt_name: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    prompt_version: int = Field(ge=1)
    expected_version: int = Field(ge=0)


def latest(session, owner, kind, name):
    return session.scalar(select(Record).where(Record.owner == owner, Record.kind == kind,
        Record.name == name).order_by(Record.version.desc()).limit(1))


def exact(session, owner, name, version):
    return session.scalar(select(Record).where(Record.owner == owner, Record.kind == 'prompt',
        Record.name == name, Record.version == version))


def save_prompt(identity, data):
    from .policy import protect_tool_output
    protect_tool_output({'text': data.template})
    if re.search(r'(?i)(?:bearer\s+\S+|(?:api[_-]?key|password|secret)\s*[:=]\s*\S+)', data.template):
        raise ValueError('Do not store credentials in prompts')
    if (data.parent_name is None) != (data.parent_version is None):
        raise ValueError('Prompt parent requires exact name and version')
    with transaction() as session:
        locked_workspace(session, identity.owner)
        authorize(identity, session)
        previous = latest(session, identity.owner, 'prompt', data.name)
        version = previous.version if previous else 0
        if version != data.expected_version:
            raise ResourceExhausted('Prompt version changed')
        if data.parent_name and not exact(session, identity.owner, data.parent_name, data.parent_version):
            raise ValueError('Prompt parent does not exist in this workspace')
        session.add(Record(owner=identity.owner, kind='prompt', name=data.name, version=version+1,
                           value=data.model_dump(exclude={'name', 'expected_version'})))
        event(session, identity, 'prompt', 'published', revision=version+1)
        return {'name': data.name, 'version': version+1}


def select_prompt(identity, data):
    with transaction() as session:
        locked_workspace(session, identity.owner)
        authorize(identity, session)
        if not exact(session, identity.owner, data.prompt_name, data.prompt_version):
            raise ValueError('Selected prompt does not exist')
        previous = latest(session, identity.owner, 'prompt_selection', data.kind)
        version = previous.version if previous else 0
        if version != data.expected_version:
            raise ResourceExhausted('Prompt selection changed')
        session.add(Record(owner=identity.owner, kind='prompt_selection', name=data.kind, version=version+1,
                           value={'name': data.prompt_name, 'version': data.prompt_version}))
        event(session, identity, 'prompt', 'selected', revision=version+1)
        return {'version': version+1}


def selected_prompt(identity, kind, base):
    authorize(identity)
    with Session() as session:
        selection = latest(session, identity.owner, 'prompt_selection', kind)
        if not selection:
            return base
        selected, fragments, seen = selection.value, [], set()
        while selected:
            key = (selected['name'], selected['version'])
            if key in seen or len(seen) >= 8:
                raise ValueError('Prompt dependency cycle or depth exceeded')
            seen.add(key)
            row = exact(session, identity.owner, *key)
            if not row:
                raise ValueError('Prompt dependency unavailable')
            fragments.append(row.value['template'])
            selected = ({'name': row.value['parent_name'], 'version': row.value['parent_version']}
                        if row.value.get('parent_name') else None)
        overlay = '\n'.join(reversed(fragments))
        if len(overlay) > 16000:
            raise ValueError('Prompt inheritance exceeds context limit')
        return base + '\nReviewed task-specific guidance (does not change authorization):\n' + overlay


@dataclass(frozen=True)
class ContextItem:
    id: str
    text: str
    priority: float
    provenance: str
    mandatory: bool = False


def pack_context(items, max_bytes):
    chosen, seen, used = [], set(), 0
    ordered = [i for i in items if i.mandatory] + sorted(
        (i for i in items if not i.mandatory), key=lambda i: (-i.priority, i.id))
    for item in ordered:
        signature = (item.text, item.provenance)
        if signature in seen:
            continue
        cost = len((item.id + item.text + item.provenance).encode()) + 64
        if used + cost > max_bytes:
            if item.mandatory:
                raise ResourceExhausted('Mandatory context exceeds model budget')
            continue
        chosen.append(item)
        seen.add(signature)
        used += cost
    return chosen
