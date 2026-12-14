"""Private in-app notifications."""
import sqlalchemy as sa
from alembic import op

revision = "b8fa9041d251"
down_revision = "ae0d953811ca"
branch_labels = depends_on = None


def upgrade():
    op.create_table("notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(48), nullable=False),
        sa.Column("message", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "event_id", "kind", name="uq_notifications_event"))
    op.create_index("ix_notifications_inbox", "notifications", ["user_id", "created_at", "id"])


def downgrade():
    op.drop_table("notifications")
