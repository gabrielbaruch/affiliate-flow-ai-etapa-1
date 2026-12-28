"""Leitura do conteúdo do vídeo. Desligada: nenhum serviço gratuito foi autorizado.

Um adaptador futuro devolve em uma frase o que aparece no vídeo e é registrado em `watcher`.
Até lá, a descrição usa o cadastro do produto e o que a pessoa escrever.
"""

from pathlib import Path
from typing import Protocol


class Watcher(Protocol):
    def describe(self, path: Path) -> str: ...


def watcher() -> Watcher | None:
    return None
