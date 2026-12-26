"""Erros de regra de negócio. Os serviços lançam; app/core/http.py converte em HTTP."""


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class ProviderError(Exception):
    """Falha ou resposta inutilizável de um provedor de conteúdo (HTTP 502)."""


class FieldError(Exception):
    """Valor recusado em um campo específico (HTTP 422)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
