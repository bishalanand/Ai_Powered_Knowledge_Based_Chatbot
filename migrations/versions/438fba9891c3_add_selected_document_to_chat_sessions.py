"""add selected document to chat sessions

Revision ID: 438fba9891c3
Revises: 487fbb968c6d
Create Date: 2026-12-02 01:20:03.163414

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '438fba9891c3'
down_revision: Union[str, Sequence[str], None] = '487fbb968c6d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column("selected_document_id", sa.Uuid(), nullable=True)
    )

    op.create_foreign_key(
        "fk_chat_sessions_selected_document_id",
        "chat_sessions",
        "documents",
        ["selected_document_id"],
        ["id"],
        ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_chat_sessions_selected_document_id",
        "chat_sessions",
        type_="foreignkey"
    )

    op.drop_column("chat_sessions", "selected_document_id")
