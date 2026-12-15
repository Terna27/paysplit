"""Separate Monnify test card checkouts from virtual account deposits."""
from alembic import op
import sqlalchemy as sa

revision = "e1c56f4bf320"
down_revision = "d73cb52aa8b1"
branch_labels = depends_on = None


def upgrade():
    op.create_table("sandbox_checkouts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor", sa.Uuid(), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("salary_accounts.id"), nullable=False),
        sa.Column("amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column("transaction", sa.String(180), unique=True),
        sa.Column("payment_id", sa.Uuid(), sa.ForeignKey("salary_payments.id"), unique=True),
        *[sa.Column(n, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
          for n in ("created_at", "updated_at")])


    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE public.sandbox_checkouts ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON TABLE public.sandbox_checkouts FROM PUBLIC, anon, authenticated")

def downgrade():
    op.drop_table("sandbox_checkouts")
