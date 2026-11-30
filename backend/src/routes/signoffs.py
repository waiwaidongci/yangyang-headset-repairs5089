from uuid import UUID

from fastapi import APIRouter, Depends

from src.cache import write_allowed
from src.enums import Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.signoffs import SignoffInput, SignoffItem
from src.services import signoffs


router = APIRouter(prefix="/runs/{run_id}", tags=["Warehouse signoff"])


@router.get("/signoff", response_model=SignoffItem)
def read_signoff(run_id: UUID, _user=Depends(current_user)):
    return signoffs.read(run_id)


@router.put("/signoff", response_model=SignoffItem)
def sign_off(run_id: UUID, data: SignoffInput, user=Depends(require(Role.KEEPER))):
    if not write_allowed(f"signoff:{user['id']}", 20):
        raise Problem(429, "signoff_limited", "Signoff quota reached.")
    return signoffs.decide(run_id, user["id"], data)
