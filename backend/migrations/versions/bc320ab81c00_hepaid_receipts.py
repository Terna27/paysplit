from alembic import op
import sqlalchemy as sa

revision = "bc320ab81c00"
down_revision = "091bb516e4ac"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("hepaid_receipts",
        sa.Column("payment_id", sa.Uuid(), sa.ForeignKey("salary_payments.id"), primary_key=True),
        sa.Column("gross_kobo", sa.BigInteger(), nullable=False),
        sa.Column("fee_kobo", sa.BigInteger(), nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(200)),
        sa.CheckConstraint("fee_kobo >= 0 AND gross_kobo > fee_kobo", name="ck_hepaid_amounts"))
    op.execute("ALTER TABLE public.hepaid_receipts ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON TABLE public.hepaid_receipts FROM PUBLIC, anon, authenticated")


def downgrade():
    op.drop_table("hepaid_receipts")
