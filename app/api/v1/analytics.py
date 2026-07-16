from datetime import date

from fastapi import APIRouter, Query

from app.api.deps import CurrentUserIdDep, DatabaseDep
from app.core.exceptions import FieldValidationError
from app.core.time import current_month_str, is_valid_month_str, month_bounds, parse_month
from app.schemas.analytics import ByCategoryOut, CompareOut, SummaryOut, TrendOut
from app.services import analytics_service

router = APIRouter()


def _validate_month_param(month: str) -> None:
    if not is_valid_month_str(month):
        raise FieldValidationError("month", "Choose a valid month")


@router.get("/summary", response_model=SummaryOut)
async def summary(user_id: CurrentUserIdDep, db: DatabaseDep, month: str = Query(default_factory=current_month_str)):
    _validate_month_param(month)
    return await analytics_service.get_summary(db, user_id, month)


@router.get("/by-category", response_model=ByCategoryOut)
async def by_category(
    user_id: CurrentUserIdDep,
    db: DatabaseDep,
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
):
    if start_date is None or end_date is None:
        default_start, default_end = month_bounds(parse_month(current_month_str()))
        start_date = start_date or default_start
        end_date = end_date or default_end
    if start_date > end_date:
        raise FieldValidationError("end_date", "End date must be on or after start date")
    return await analytics_service.get_by_category(db, user_id, start_date, end_date)


@router.get("/trend", response_model=TrendOut)
async def trend(user_id: CurrentUserIdDep, db: DatabaseDep, months: int = Query(6, ge=1, le=24)):
    return await analytics_service.get_trend(db, user_id, months)


@router.get("/compare", response_model=CompareOut)
async def compare(user_id: CurrentUserIdDep, db: DatabaseDep, month: str = Query(default_factory=current_month_str)):
    _validate_month_param(month)
    return await analytics_service.get_compare(db, user_id, month)
