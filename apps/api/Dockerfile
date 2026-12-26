# Uma imagem para api, worker e migrate. A mesma em desenvolvimento e em produção.
FROM python:3.13-slim AS builder
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /srv
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.14.0
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

FROM builder AS builder-test
RUN uv sync --frozen --no-cache

# Sem uv nem compiladores: só o Python, as dependências e o código.
FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH
WORKDIR /srv
# O pip só serve para instalar pacotes; aqui seria apenas mais código vulnerável.
RUN python -m pip uninstall --yes --quiet --root-user-action=ignore pip \
    && useradd --uid 1000 --create-home app \
    && install -d -o app -g app /srv/videos
COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM runtime AS test
COPY --from=builder-test /opt/venv /opt/venv
COPY pyproject.toml ./
COPY tests ./tests
CMD ["pytest"]
