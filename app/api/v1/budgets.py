from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUserIdDep, DatabaseDep
from app.core.exceptions import FieldValidationError
from app.core.time import current_month_str, is_valid_month_str
from app.schemas.budget import BudgetBoardOut, BudgetPut, BudgetPutOut
from app.services import budget_service

router = APIRouter()


def _validate_month_param(month: str, field: str = "month") -> None:
    if not is_valid_month_str(month):
        raise FieldValidationError(field, "Choose a valid month")


@router.get("", response_model=BudgetBoardOut)
async def get_budget_board(user_id: CurrentUserIdDep, db: DatabaseDep, month: str = Query(default_factory=current_month_str)):
    _validate_month_param(month)
    return await budget_service.get_budget_board(db, user_id, month)


@router.put("/{category_id}", response_model=BudgetPutOut)
async def upsert_budget(category_id: int, body: BudgetPut, user_id: CurrentUserIdDep, db: DatabaseDep):
    return await budget_service.upsert_budget(db, user_id, category_id, body)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_budget(category_id: int, user_id: CurrentUserIdDep, db: DatabaseDep, month: str = Query(...)):
    _validate_month_param(month)
    await budget_service.delete_budget(db, user_id, category_id, month)
