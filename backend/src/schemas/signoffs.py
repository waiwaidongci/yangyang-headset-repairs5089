from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SignoffInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(min_length=8, max_length=600)


class SignoffItem(BaseModel):
    run_id: UUID
    keeper_id: UUID
    keeper: str
    note: str
    identity_seq: int
    rate_error: float
    created_at: datetime
