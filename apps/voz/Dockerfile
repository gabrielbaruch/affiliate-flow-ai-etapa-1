# Narração local. Separado da API porque o Piper é GPL.
FROM python:3.13-slim AS builder
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /srv
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.14.0
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-cache

FROM builder AS vozes
RUN uv sync --frozen --no-cache --group modelo
COPY baixar_vozes.py ./
RUN /opt/venv/bin/python baixar_vozes.py /srv/vozes \
    && for voz in cadu jeff; do \
         /opt/venv/bin/python -m piper_tts.patch_voice_with_alignment "/srv/vozes/$voz.onnx" || exit 1; \
       done

FROM builder AS builder-test
RUN uv sync --frozen --no-cache --group dev

FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH
WORKDIR /srv/app
RUN python -m pip uninstall --yes --quiet --root-user-action=ignore pip \
    && useradd --uid 1000 --create-home app \
    && install -d -o app -g app /srv/cache
COPY --from=builder /opt/venv /opt/venv
COPY --from=vozes /srv/vozes /srv/vozes
COPY README.md leitura.py servidor.py ./
USER app
EXPOSE 8001
CMD ["python", "servidor.py"]

FROM runtime AS test
COPY --from=builder-test /opt/venv /opt/venv
COPY pyproject.toml ./
COPY tests ./tests
CMD ["pytest"]
