from app.core.errors import FieldError
from app.modules.content.providers.base import ContentProvider
from app.modules.content.providers.templates import TemplateProvider

_providers: dict[str, ContentProvider] = {}


def register(provider: ContentProvider) -> None:
    _providers[provider.key] = provider


def all_providers() -> list[ContentProvider]:
    return list(_providers.values())


def get_provider(key: str) -> ContentProvider:
    try:
        return _providers[key]
    except KeyError as exc:
        raise FieldError("provider", "Provedor não encontrado.") from exc


register(TemplateProvider())
