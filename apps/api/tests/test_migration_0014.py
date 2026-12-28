"""A versão com vídeos enviados preserva o que existia e só volta quando nada se perde."""

import uuid

from sqlalchemy import text

from tests.conftest import run_alembic
from tests.test_migration_0007 import INSERT

VIDEO = """
INSERT INTO videos (id, product_id, title, spec, revision, search_text)
VALUES (:id, :product, 'Antigo', '{"template": "fullscreen"}', 1, 'antigo')
"""
JOB = """
INSERT INTO video_jobs (id, video_id, kind, status, progress, revision, spec, media)
VALUES (:id, :video, 'export', 'succeeded', 100, 1, '{}', '[]')
"""
UPLOAD = """
INSERT INTO uploaded_videos (id, filename, title, fingerprint, size_bytes, received_bytes,
    status, progress, about, caption, hashtags, rights_confirmed_at)
VALUES (:id, 'a.mp4', 'a', 'x', 10, 5, 'uploading', 0, '', '', '[]', now())
"""


def test_old_videos_survive_and_sent_ones_block_the_way_back(owner_engine):
    product, video, job, upload = (uuid.uuid4() for _ in range(4))

    def run(sql, **values):
        with owner_engine.begin() as connection:
            return connection.execute(text(sql), values)

    def read(new=False):
        rows = []
        for table, added in (("videos", ["origin"]), ("video_jobs", ["keep_file"])):
            row = dict(run(f"SELECT * FROM {table}").mappings().one())
            if new:
                assert [row.pop(name) for name in added] in (["studio"], [False])
                row.pop("removal_reason", None)
            rows.append(row)
        return rows

    assert run_alembic("downgrade", "0013").returncode == 0
    try:
        run(INSERT, id=product)
        run(VIDEO, id=video, product=product)
        run(JOB, id=job, video=video)
        before = read()
        result = run_alembic("upgrade", "head")
        assert result.returncode == 0, result.stderr
        assert read(new=True) == before
        run(UPLOAD, id=upload)
        refused = run_alembic("downgrade", "0013")
        assert refused.returncode != 0
        assert "1 vídeo(s) enviado(s)" in refused.stderr
        assert read(new=True) == before
        run("DELETE FROM uploaded_videos")
        result = run_alembic("downgrade", "0013")
        assert result.returncode == 0, result.stderr
        assert read() == before
    finally:
        result = run_alembic("upgrade", "head")
        assert result.returncode == 0, result.stderr
