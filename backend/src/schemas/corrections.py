from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AliasPair(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    old_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    new_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")


class CorrectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    aliases: list[AliasPair] = Field(min_length=1, max_length=200)
    note: str = Field(min_length=8, max_length=600)


class CorrectionItem(BaseModel):
    id: UUID
    dataset_id: UUID
    seq: int
    alias: list[list[str]]
    note: str
    created_by: str | None = None
    created_at: datetime
