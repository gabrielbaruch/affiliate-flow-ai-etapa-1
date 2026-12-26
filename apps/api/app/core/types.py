import unicodedata
from typing import Annotated

from fastapi import Query
from pydantic import AfterValidator, BaseModel, StringConstraints


def _reject_control_chars(value: str) -> str:
    if any(unicodedata.category(char) == "Cc" and char not in "\n\t" for char in value):
        raise ValueError("Contém caracteres inválidos.")
    return value


CleanText = Annotated[
    str, StringConstraints(strip_whitespace=True), AfterValidator(_reject_control_chars)
]
Name = Annotated[CleanText, StringConstraints(min_length=2, max_length=200)]
SearchTerm = Annotated[CleanText | None, Query(max_length=200)]
PageNumber = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


def fold(value: str) -> str:
    """Minúsculas e sem acentos, para pesquisa."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))
