from datetime import datetime
from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, PlainSerializer

# Money is a string with exactly 2 decimals in every API response (D-09).
MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]

# All DB DATETIME columns are naive-UTC (§16.6); render with a trailing Z in JSON.
UtcDatetimeOut = Annotated[datetime, PlainSerializer(lambda v: v.isoformat(timespec="seconds") + "Z", return_type=str)]

ItemT = TypeVar("ItemT")


class PageOut(BaseModel, Generic[ItemT]):
    items: list[ItemT]
    page: int
    page_size: int
    total_items: int
    total_pages: int


def to_page_out(items: list, total: int, page: int, page_size: int) -> dict:
    total_pages = (total + page_size - 1) // page_size if total > 0 else 0
    return {"items": items, "page": page, "page_size": page_size, "total_items": total, "total_pages": total_pages}
