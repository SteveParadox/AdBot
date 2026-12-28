"""Authenticated registry. Never accept operations, fixtures or approval state from task content."""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

from ...api_support import Limit, Offset, Owner
from ...db import transaction
from . import registry

router = APIRouter(prefix="/api/skills/v1", tags=["skills"])


class SourceTask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: str = Field(min_length=1, max_length=36)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    digest: str = Field(pattern="^[0-9a-f]{64}$")
    revision: int = Field(ge=1, strict=True)
    action: Literal["approve", "retire", "rollback"]
    acknowledge_mapping: bool = Field(default=False, strict=True)
    acknowledge_lookup: bool = Field(default=False, strict=True)
    acknowledge_recovery: bool = Field(default=False, strict=True)
    acknowledge_ordering: bool = Field(default=False, strict=True)


@router.get("")
def skills(owner: Owner, offset: Offset = 0, limit: Limit = 25, website_id: str | None = None):
    with transaction() as session:
        return registry.discover(session, owner, offset, limit, website_id)


def _change(operation, owner, *args):
    try:
        with transaction() as session:
            return registry.presented(session, owner, [operation(session, owner, *args)])[0]
    except ValueError:
        raise HTTPException(422, "Skill requires a compatible verified source, passing fixtures and available budget") from None
    except IntegrityError:
        raise HTTPException(409, "Skill changed; refresh before reviewing") from None


@router.post("/from-task")
def propose(source: SourceTask, owner: Owner):
    return _change(registry.suggest, owner, source.job_id)


@router.post("/{identifier}/review")
def review(identifier: str, decision: Decision, owner: Owner):
    return _change(registry.review, owner, identifier, decision)
