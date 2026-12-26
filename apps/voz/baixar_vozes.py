# SPDX-License-Identifier: GPL-3.0-or-later
"""Baixa os modelos de voz na construção da imagem e confere cada arquivo."""

import hashlib
import sys
import time
import urllib.request
from pathlib import Path

REVISION = "6992629d6fdfcf57cbf19cae34e747a532a390f6"
BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION}/pt/pt_BR"
FILES = {
    "cadu.onnx": "d5a662e3f606d5a49dd29ba9ce90c304ae45dd9543f8b0c773bcb0de282499de",
    "cadu.onnx.json": "28c27ae86debf5e304176c5be533bbb3a483e456f42272eeb7dbfede48dae741",
    "jeff.onnx": "82ddcdb01a0342f078bd89ce2815eda27185818d15e15f06fb9a72ac3bce94e1",
    "jeff.onnx.json": "8dc6e33760a02bc217ae83f8a8ede973c08b0e46c240f48f7f9fb9f0dbe45e0b",
}


def download(name: str, digest: str, folder: Path) -> None:
    voice, extension = name.split(".", 1)
    url = f"{BASE}/{voice}/medium/pt_BR-{voice}-medium.{extension}"
    for attempt in range(1, 5):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310
                content = response.read()
            if hashlib.sha256(content).hexdigest() != digest:
                raise OSError("arquivo diferente do esperado")
            (folder / name).write_bytes(content)
            return
        except OSError as exc:
            print(f"{name}: tentativa {attempt} falhou ({exc})", file=sys.stderr)
            time.sleep(attempt * 3)
    sys.exit(f"Nao foi possivel baixar a voz {name}. Confira a internet e tente de novo.")


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    for file_name, file_digest in FILES.items():
        download(file_name, file_digest, target)
