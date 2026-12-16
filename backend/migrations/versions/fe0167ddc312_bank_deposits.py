"""Durable sandbox personal bank deposit requests."""
import sqlalchemy as sa
from alembic import op

revision = "fe0167ddc312"
down_revision = "f6a081e39312"
branch_labels = depends_on = None


def upgrade():
    op.create_table("personal_bank_deposits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("profiles.id"), nullable=False, index=True),
        sa.Column("wallet_id", sa.Uuid(), sa.ForeignKey("wallets.id"), nullable=False),
        sa.Column("amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column("created", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False))
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE personal_bank_deposits ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON personal_bank_deposits FROM PUBLIC")
        for role in ("anon", "authenticated"):
            op.execute(f"""DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                    REVOKE ALL ON personal_bank_deposits FROM {role};
                END IF;
            END $$""")


def downgrade():
    op.drop_table("personal_bank_deposits")
