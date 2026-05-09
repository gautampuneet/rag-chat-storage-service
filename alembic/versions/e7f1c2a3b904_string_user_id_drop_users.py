"""String user_id on chat_sessions; drop users."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e7f1c2a3b904"
down_revision: Union[str, None] = "d4e8f0a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("chat_sessions_user_id_fkey", "chat_sessions", type_="foreignkey")
    op.alter_column(
        "chat_sessions",
        "user_id",
        existing_type=postgresql.UUID(as_uuid=True),
        type_=sa.String(length=255),
        existing_nullable=False,
        postgresql_using="user_id::text",
    )
    op.drop_table("users")


def downgrade() -> None:
    raise NotImplementedError(
        "Cannot downgrade safely: user_id values may not be UUIDs. Restore from a backup instead."
    )
