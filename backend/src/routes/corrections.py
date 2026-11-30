from uuid import UUID

from fastapi import APIRouter, Depends

from src.cache import write_allowed
from src.domain.contract import RESOURCE
from src.enums import Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.corrections import CorrectionInput, CorrectionItem
from src.services import corrections


router = APIRouter(prefix=f"/{RESOURCE}/{{dataset_id}}/corrections", tags=["Identity corrections"])


@router.post("", status_code=201)
def post_correction(
    dataset_id: UUID,
    data: CorrectionInput,
    user=Depends(require(Role.ANALYST)),
):
    if not write_allowed(f"correction:{user['id']}", 12):
        raise Problem(429, "correction_limited", "Correction quota reached.")
    return corrections.post(dataset_id, data, user["id"])


@router.get("", response_model=list[CorrectionItem])
def read_ledger(dataset_id: UUID, _user=Depends(current_user)):
    return corrections.ledger(dataset_id)
