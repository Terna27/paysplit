"""Queue new beneficiary allocations only. Legacy transfers need reconciliation."""
from alembic import op
import sqlalchemy as sa

revision = "d73cb52aa8b1"
down_revision = "c0de251218ad"
branch_labels = depends_on = None


def stamp(name):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade():
    op.create_table("beneficiary_payouts",
        sa.Column("allocation_id", sa.Uuid(), sa.ForeignKey("split_allocations.id"), primary_key=True),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("submissions", sa.Integer(), nullable=False),
        stamp("created_at"), stamp("updated_at"))
    op.create_index("ix_beneficiary_payouts_state", "beneficiary_payouts", ["state"])
    op.create_table("payout_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("allocation_id", sa.Uuid(), sa.ForeignKey("beneficiary_payouts.allocation_id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        stamp("created_at"),
        sa.UniqueConstraint("allocation_id", "version", name="uq_payout_version"))
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE beneficiary_payouts ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE payout_attempts ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_table("payout_attempts")
    op.drop_table("beneficiary_payouts")
