"""Publicador: executa os pedidos confirmados. Roda com `python -m app.publisher`.

É um processo próprio para que um envio demorado não pare o painel nem os vídeos. A fila é o
banco: nenhuma mensagem pode ser entregue duas vezes.
"""

import logging
import signal
import threading

from app.core import models  # noqa: F401  (registra todos os modelos)
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.modules.publishing.base import mark_alive, mark_stopped
from app.modules.publishing.engine import run_once

logger = logging.getLogger("publicador")
IDLE_SECONDS = 3


def main() -> None:
    logging.basicConfig(
        level=get_settings().log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())
    logger.info("publicador_pronto")
    while not stop.is_set():
        worked = None
        try:
            mark_alive()
            with get_sessionmaker()() as db:
                worked = run_once(db)
        except Exception as exc:
            # Só o tipo: a mensagem pode trazer dados. O pedido é retomado pelas regras do motor.
            logger.error("publicador_erro tipo=%s", type(exc).__name__)
        if worked is None:
            stop.wait(IDLE_SECONDS)
    mark_stopped()


if __name__ == "__main__":
    main()
