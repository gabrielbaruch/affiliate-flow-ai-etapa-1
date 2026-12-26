"""Mídia de teste própria: desenhos e tons gerados na hora, sem nenhum material de terceiros."""

import subprocess
import tempfile
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from app.core import ffmpeg

H264 = ("-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p")


@lru_cache
def generate(extension: str, *args: str) -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / f"amostra.{extension}"
        command = [ffmpeg.executable(), "-v", "error", *args, str(target)]
        subprocess.run(command, check=True, timeout=60)
        return target.read_bytes()


def tone(extension="wav", seconds=2.0, hertz=440, volume=1.0) -> bytes:
    source = f"sine=frequency={hertz}:duration={seconds}"
    return generate(extension, "-f", "lavfi", "-i", source, "-af", f"volume={volume}")


def clip(extension="mp4", seconds=2.0, size="320x240", color="red", hertz=None, codec=H264):
    args = ["-f", "lavfi", "-i", f"color=c={color}:s={size}:r=25:d={seconds}"]
    if hertz:
        args += ["-f", "lavfi", "-i", f"sine=frequency={hertz}:duration={seconds}"]
    return generate(extension, *args, *codec)


def photo(color="#0b6352", size=(800, 600), image_format="JPEG") -> bytes:
    image = Image.new("RGB", size, color)
    side = min(size) // 4
    center = (size[0] // 2, size[1] // 2)
    area = (center[0] - side, center[1] - side, center[0] + side, center[1] + side)
    ImageDraw.Draw(image).ellipse(area, fill="#f2b632")
    buffer = BytesIO()
    image.save(buffer, image_format)
    return buffer.getvalue()
