import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.types import CleanText


class CategoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[CleanText, StringConstraints(min_length=2, max_length=80)]


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class CategoryListItem(CategoryOut):
    product_count: int
