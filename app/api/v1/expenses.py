from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUserIdDep, DatabaseDep
from app.core.config import PAYMENT_METHODS
from app.core.exceptions import FieldValidationError
from app.schemas.common import PageOut, to_page_out
from app.schemas.expense import ExpenseCreate, ExpenseListFilters, ExpenseOut, ExpenseUpdate
from app.services import expense_service

router = APIRouter()


@router.get("", response_model=PageOut[ExpenseOut])
async def list_expenses(
    user_id: CurrentUserIdDep,
    db: DatabaseDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category_id: int | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    q: str | None = Query(None, max_length=100),
    payment_method: str | None = Query(None),
    min_amount: Decimal | None = Query(None),
    max_amount: Decimal | None = Query(None),
    sort_by: Literal["expense_date", "amount", "created_at"] = Query("expense_date"),
    sort_dir: Literal["asc", "desc"] = Query("desc"),
):
    if start_date is not None and end_date is not None and start_date > end_date:
        raise FieldValidationError("end_date", "End date must be on or after start date")
    if min_amount is not None and max_amount is not None and min_amount > max_amount:
        raise FieldValidationError("max_amount", "Maximum amount must be at least the minimum")
    if payment_method is not None and payment_method not in PAYMENT_METHODS:
        raise FieldValidationError("payment_method", "Choose a valid payment method")

    filters = ExpenseListFilters(
        page=page,
        page_size=page_size,
        category_id=category_id,
        start_date=start_date,
        end_date=end_date,
        q=q.strip() if q else None,
        payment_method=payment_method,
        min_amount=min_amount,
        max_amount=max_amount,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    items, total = await expense_service.list_expenses(db, user_id, filters)
    return to_page_out(items, total, page, page_size)


@router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
async def create_expense(body: ExpenseCreate, user_id: CurrentUserIdDep, db: DatabaseDep):
    return await expense_service.create_expense(db, user_id, body)


@router.get("/{expense_id}", response_model=ExpenseOut)
async def get_expense(expense_id: int, user_id: CurrentUserIdDep, db: DatabaseDep):
    return await expense_service.get_expense(db, user_id, expense_id)


@router.patch("/{expense_id}", response_model=ExpenseOut)
async def update_expense(expense_id: int, body: ExpenseUpdate, user_id: CurrentUserIdDep, db: DatabaseDep):
    return await expense_service.update_expense(db, user_id, expense_id, body)


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_expense(expense_id: int, user_id: CurrentUserIdDep, db: DatabaseDep):
    await expense_service.delete_expense(db, user_id, expense_id)
