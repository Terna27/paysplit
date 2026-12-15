"""Immutable sandbox PayTags and private PIN verification state."""
from alembic import op
import sqlalchemy as sa

revision = "f6a081e39312"
down_revision = "e1c56f4bf320"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "personal_paytags",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("profiles.id"), primary_key=True),
        sa.Column("tag", sa.String(24), unique=True, nullable=False),
        sa.Column("wallet_id", sa.Uuid(), sa.ForeignKey("wallets.id"), unique=True, nullable=False),
        sa.Column("salt", sa.LargeBinary(), nullable=False),
        sa.Column("verifier", sa.LargeBinary(), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("blocked_until", sa.BigInteger(), nullable=False),
    )
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE personal_paytags ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON personal_paytags FROM PUBLIC")
        for role in ("anon", "authenticated"):
            op.execute(f"""DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                    REVOKE ALL ON personal_paytags FROM {role};
                END IF;
            END $$""")


def downgrade():
    op.drop_table("personal_paytags")
