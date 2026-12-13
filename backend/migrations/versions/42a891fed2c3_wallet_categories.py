"""Store categories without rewriting existing wallets."""
from alembic import op
import sqlalchemy as sa

revision = "42a891fed2c3"
down_revision = "bc320ab81c00"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("wallet_categories",
        sa.Column("wallet_id", sa.Uuid(), sa.ForeignKey("wallets.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("category", sa.String(24), nullable=False))
    op.execute("ALTER TABLE public.wallet_categories ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON TABLE public.wallet_categories FROM PUBLIC, anon, authenticated")


def downgrade():
    op.drop_table("wallet_categories")
