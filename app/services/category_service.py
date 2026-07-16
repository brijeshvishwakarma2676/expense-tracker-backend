from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import CategoryInUseError, CategoryNameTakenError, CategoryNotFoundError
from app.models.category import Category
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreate, CategoryUpdate


async def get_categories(db: AsyncSession, user_id: int) -> list[Category]:
    return await CategoryRepository(db).list_active_for_user(user_id)


async def create_category(db: AsyncSession, request: CategoryCreate, user_id: int) -> Category:
    repo = CategoryRepository(db)
    if await repo.find_active_by_name_ci(user_id, request.name) is not None:
        raise CategoryNameTakenError(request.name)
    return await repo.create(user_id=user_id, name=request.name, color=request.color, icon=request.icon, is_default=False)


async def update_category(db: AsyncSession, category_id: int, request: CategoryUpdate, user_id: int) -> Category:
    repo = CategoryRepository(db)
    category = await repo.get_by_id_for_user(category_id, user_id)
    if category is None:
        raise CategoryNotFoundError()

    if request.name is not None and await repo.find_active_by_name_ci(user_id, request.name, exclude_id=category_id) is not None:
        raise CategoryNameTakenError(request.name)

    for field in ("name", "color", "icon"):
        value = getattr(request, field)
        if value is not None:
            setattr(category, field, value)

    await db.flush()
    await db.refresh(category, attribute_names=["updated_at"])
    return category


async def delete_category(db: AsyncSession, category_id: int, user_id: int) -> None:
    repo = CategoryRepository(db)
    category = await repo.get_by_id_for_user(category_id, user_id)
    if category is None:
        raise CategoryNotFoundError()

    expense_count = await repo.count_active_expenses(category_id, user_id)
    if expense_count > 0:
        raise CategoryInUseError(expense_count)

    await repo.soft_delete(category)
    await repo.delete_budgets_for_category(category_id, user_id)
