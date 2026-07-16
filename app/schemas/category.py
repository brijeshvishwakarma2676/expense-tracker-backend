import re

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.config import ICON_SET
from app.schemas.common import UtcDatetimeOut

COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _validate_name(v: str) -> str:
    v = v.strip()
    if not (1 <= len(v) <= 50):
        raise ValueError("Name must be 1–50 characters")
    return v


def _validate_color(v: str) -> str:
    if not COLOR_PATTERN.match(v):
        raise ValueError("Pick a color from the palette")
    return v


def _validate_icon(v: str) -> str:
    if v not in ICON_SET:
        raise ValueError("Pick an icon from the list")
    return v


class CategoryCreate(BaseModel):
    name: str
    color: str
    icon: str

    _v_name = field_validator("name")(_validate_name)
    _v_color = field_validator("color")(_validate_color)
    _v_icon = field_validator("icon")(_validate_icon)


class CategoryUpdate(BaseModel):
    name: str | None = None
    color: str | None = None
    icon: str | None = None

    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str | None) -> str | None:
        return _validate_name(v) if v is not None else v

    @field_validator("color")
    @classmethod
    def _check_color(cls, v: str | None) -> str | None:
        return _validate_color(v) if v is not None else v

    @field_validator("icon")
    @classmethod
    def _check_icon(cls, v: str | None) -> str | None:
        return _validate_icon(v) if v is not None else v


class CategoryOut(BaseModel):
    id: int
    name: str
    color: str
    icon: str
    is_default: bool
    created_at: UtcDatetimeOut
    updated_at: UtcDatetimeOut

    model_config = ConfigDict(from_attributes=True)


class CategoryEmbedOut(BaseModel):
    id: int
    name: str
    color: str
    icon: str

    model_config = ConfigDict(from_attributes=True)


class CategoryListOut(BaseModel):
    items: list[CategoryOut]
