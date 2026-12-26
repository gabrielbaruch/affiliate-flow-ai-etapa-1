from datetime import date, datetime
from zoneinfo import ZoneInfo


def today() -> date:
    """Data de hoje no horário de Brasília, usada em prazos definidos pelo usuário."""
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()
