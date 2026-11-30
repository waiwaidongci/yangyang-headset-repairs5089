from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from src.domain.contract import Parameters
from src.enums import GovernanceState, RunState


class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: UUID
    parameters: Parameters = Parameters()


class RunItem(BaseModel):
    id: UUID
    dataset_id: UUID
    state: RunState
    parameters: Parameters
    attempts: int
    created_at: datetime
    finished_at: datetime | None
    failure: str | None
    identity_seq: int
    supersedes_run_id: UUID | None
    governance_state: GovernanceState


class RunDetail(RunItem):
    report: dict[str, Any] | None
