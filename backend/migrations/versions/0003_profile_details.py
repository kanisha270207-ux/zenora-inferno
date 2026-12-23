"""profile details and uploaded pictures

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None
FIELDS = {"job_title": 120, "institution": 160, "location": 120, "bio": 500}


def upgrade() -> None:
    with op.batch_alter_table("users") as t:
        t.alter_column("photo_url", existing_type=sa.String(1000), type_=sa.Text(), existing_nullable=True)
        for name, size in FIELDS.items():
            t.add_column(sa.Column(name, sa.String(size), nullable=False, server_default=""))


def downgrade() -> None:
    op.execute("UPDATE users SET photo_url = NULL WHERE length(photo_url) > 1000")
    with op.batch_alter_table("users") as t:
        for name in FIELDS:
            t.drop_column(name)
        t.alter_column("photo_url", existing_type=sa.Text(), type_=sa.String(1000), existing_nullable=True)
