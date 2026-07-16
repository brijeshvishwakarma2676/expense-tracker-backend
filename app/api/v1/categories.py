from fastapi import APIRouter, status

from app.api.deps import CurrentUserIdDep, DatabaseDep
from app.schemas.category import CategoryCreate, CategoryListOut, CategoryOut, CategoryUpdate
from app.services import category_service

router = APIRouter()


@router.get("", response_model=CategoryListOut)
async def list_categories(user_id: CurrentUserIdDep, db: DatabaseDep):
    items = await category_service.get_categories(db, user_id)
    return {"items": items}


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(body: CategoryCreate, user_id: CurrentUserIdDep, db: DatabaseDep):
    return await category_service.create_category(db, body, user_id)


@router.patch("/{category_id}", response_model=CategoryOut)
async def update_category(category_id: int, body: CategoryUpdate, user_id: CurrentUserIdDep, db: DatabaseDep):
    return await category_service.update_category(db, category_id, body, user_id)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(category_id: int, user_id: CurrentUserIdDep, db: DatabaseDep):
    await category_service.delete_category(db, category_id, user_id)
