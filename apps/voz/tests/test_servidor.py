"""Síntese real, com os modelos da imagem."""

import base64
import io
import json
import threading
import urllib.error
import urllib.request
import wave
from http.server import ThreadingHTTPServer

import pytest

import servidor

PHRASES = [
    "Está pesquisando fone de ouvido? Comece por aqui.",
    "O anúncio informa: bluetooth 5.3, estojo com carregador e microfone embutido.",
    "Preço informado: R$ 1.129,90. Confira o valor atual antes de comprar.",
    "Bateria de 20 horas, cabo de 1,5 m e 100% algodão.",
    "Leia a descrição e veja se as medidas e o modelo atendem ao que você precisa.",
    "Disponível para consulta no Mercado Livre.",
    "Publicidade: o link é de afiliado e está no perfil.",
]


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(servidor, "CACHE", tmp_path)
    return tmp_path


@pytest.fixture(scope="module")
def url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def speak(url, **data):
    payload = {"text": "Olá.", "voice": "cadu", "speed": 100} | data
    request = urllib.request.Request(f"{url}/falar", json.dumps(payload).encode())
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


@pytest.mark.parametrize("voice", servidor.VOICES)
def test_every_word_has_its_exact_time(url, voice):
    for phrase in PHRASES:
        result = speak(url, text=phrase, voice=voice)
        assert result["exact"], phrase
        assert [word["text"] for word in result["words"]] == phrase.split()
        moments = [time for word in result["words"] for time in (word["start"], word["end"])]
        assert moments == sorted(moments)
        assert 0 <= moments[0] and moments[-1] <= result["seconds"]
        with wave.open(io.BytesIO(base64.b64decode(result["audio"]))) as audio:
            assert (audio.getnchannels(), audio.getsampwidth()) == (1, 2)
            assert audio.getnframes() / audio.getframerate() == result["seconds"]
            samples = memoryview(audio.readframes(audio.getnframes())).cast("h")
        assert max(samples) > 8000


def test_same_text_gives_the_same_audio(url, cache):
    first = speak(url, text="Uma frase qualquer.")
    assert speak(url, text="Uma frase qualquer.") == first
    assert len(list(cache.glob("*.json"))) == 1


def test_speed_changes_the_duration(url):
    text = "Confira o prazo de entrega e as avaliações."
    slow, fast = speak(url, text=text, speed=85), speak(url, text=text, speed=120)
    assert slow["seconds"] > fast["seconds"] * 1.15


def test_cache_has_a_limit(url, cache, monkeypatch):
    monkeypatch.setattr(servidor, "CACHE_BYTES", 1)
    speak(url, text="Primeira.")
    speak(url, text="Segunda.")
    assert len(list(cache.glob("*.json"))) == 1


@pytest.mark.parametrize(
    "data",
    [{"text": " "}, {"text": "a" * 1001}, {"voice": "../x"}, {"speed": 500}, {"text": "- -"}],
)
def test_bad_requests_are_refused(url, data):
    with pytest.raises(urllib.error.HTTPError) as error:
        speak(url, **data)
    assert error.value.code == 422


def test_uneven_count_falls_back_to_the_size_of_each_word():
    times, exact = servidor.word_times(["um", "-", "dois"], ["um", "", "dois"], [(0, 5)], 80)
    assert not exact
    assert times == [(0, 30), (30, 30), (30, 80)]
