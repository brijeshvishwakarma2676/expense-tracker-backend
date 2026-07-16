from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import CategoryNotFoundError, ExpenseNotFoundError
from app.models.expense import Expense
from app.repositories.category_repository import CategoryRepository
from app.repositories.expense_repository import ExpenseRepository
from app.schemas.expense import ExpenseCreate, ExpenseListFilters, ExpenseUpdate


async def _ensure_active_owned_category(db: AsyncSession, category_id: int, user_id: int) -> None:
    if await CategoryRepository(db).get_by_id_for_user(category_id, user_id) is None:
        raise CategoryNotFoundError()


async def list_expenses(db: AsyncSession, user_id: int, filters: ExpenseListFilters) -> tuple[list[Expense], int]:
    return await ExpenseRepository(db).list_for_user(user_id, filters)


async def get_expense(db: AsyncSession, user_id: int, expense_id: int) -> Expense:
    expense = await ExpenseRepository(db).get_active_by_id(expense_id, user_id)
    if expense is None:
        raise ExpenseNotFoundError()
    return expense


async def create_expense(db: AsyncSession, user_id: int, request: ExpenseCreate) -> Expense:
    await _ensure_active_owned_category(db, request.category_id, user_id)
    expense = Expense(
        user_id=user_id,
        category_id=request.category_id,
        amount=request.amount,
        expense_date=request.expense_date,
        note=request.note,
        payment_method=request.payment_method,
    )
    return await ExpenseRepository(db).create(expense)


async def update_expense(db: AsyncSession, user_id: int, expense_id: int, request: ExpenseUpdate) -> Expense:
    expense = await ExpenseRepository(db).get_active_by_id(expense_id, user_id)
    if expense is None:
        raise ExpenseNotFoundError()

    # exclude_unset (not exclude_none) so an explicit note="" (normalized to None by the
    # validator) still clears the note, while an omitted field leaves the column untouched.
    fields = request.model_dump(exclude_unset=True)

    if "category_id" in fields:
        await _ensure_active_owned_category(db, fields["category_id"], user_id)

    for field, value in fields.items():
        setattr(expense, field, value)

    await db.flush()
    await db.refresh(expense, attribute_names=["category", "updated_at"])
    return expense


async def delete_expense(db: AsyncSession, user_id: int, expense_id: int) -> None:
    repo = ExpenseRepository(db)
    expense = await repo.get_active_by_id(expense_id, user_id)
    if expense is None:
        raise ExpenseNotFoundError()
    await repo.soft_delete(expense)
