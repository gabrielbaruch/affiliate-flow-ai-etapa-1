from datetime import date, datetime
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")


def today() -> date:
    """Data de hoje no horário de Brasília, usada em prazos definidos pelo usuário."""
    return datetime.now(BRASILIA).date()


def local_date(moment: datetime) -> date:
    return moment.astimezone(BRASILIA).date()
