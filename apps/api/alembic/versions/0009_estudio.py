"""estúdio de vídeo: estilo, versões e legendas medidas na voz

Só acrescenta colunas, todas opcionais. A volta também retira das cenas as opções que a
versão anterior não conhece: os vídeos continuam abrindo, sem voz nem movimento novo.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SPEC_KEYS = "voice,voice_speed,caption_style,pace,effects,simulation,resolution"
SCENE_KEYS = "move,transition"


def upgrade() -> None:
    op.add_column("videos", sa.Column("style", sa.String(20)))
    op.add_column("videos", sa.Column("studio", postgresql.JSONB()))
    op.add_column("videos", sa.Column("version_group", sa.Uuid()))
    op.add_column("videos", sa.Column("version_label", sa.String(3)))
    op.create_index(op.f("ix_videos_version_group"), "videos", ["version_group"])
    op.add_column("video_jobs", sa.Column("captions", postgresql.JSONB()))


def downgrade() -> None:
    for table in ("videos", "video_jobs"):
        op.execute(
            sa.text(
                f"UPDATE {table} SET spec = jsonb_set("  # noqa: S608
                " CASE WHEN spec->>'template' IN ('impact', 'night')"
                " THEN jsonb_set(spec, '{template}', '\"fullscreen\"') ELSE spec END"
                " - string_to_array(:spec_keys, ','), '{scenes}',"
                " (SELECT jsonb_agg(scene - string_to_array(:scene_keys, ',') ORDER BY position)"
                " FROM jsonb_array_elements(spec->'scenes') WITH ORDINALITY AS s(scene, position)))"
            ).bindparams(spec_keys=SPEC_KEYS, scene_keys=SCENE_KEYS)
        )
    op.drop_column("video_jobs", "captions")
    op.drop_index(op.f("ix_videos_version_group"), table_name="videos")
    for column in ("version_label", "version_group", "studio", "style"):
        op.drop_column("videos", column)
