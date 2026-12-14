"""Optional payday reminder lead time."""
from alembic import op
import sqlalchemy as sa

revision = "c0de251218ad"
down_revision = "b8fa9041d251"
branch_labels = depends_on = None


def upgrade():
    op.create_table("payday_preferences",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("days_before", sa.Integer(), nullable=True))
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE payday_preferences ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_table("payday_preferences")
