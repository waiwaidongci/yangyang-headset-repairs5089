from uuid import UUID

from fastapi import APIRouter, Depends

from src.domain.contract import RESOURCE
from src.principal import current_user
from src.services import governance


router = APIRouter(prefix=f"/{RESOURCE}/{{dataset_id}}/governance", tags=["Correction governance"])


@router.get("")
def governance_overview(dataset_id: UUID, _user=Depends(current_user)):
    return governance.overview(dataset_id)
