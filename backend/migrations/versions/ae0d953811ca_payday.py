"""Payday estimates are optional and never authorize a transaction."""
import sqlalchemy as sa
from alembic import op

revision = "ae0d953811ca"
down_revision = "72b36c0e513f"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("profiles", sa.Column("expected_salary_day", sa.Integer(),
        sa.CheckConstraint("expected_salary_day BETWEEN 1 AND 31", name="ck_profile_salary_day"),
        nullable=True))


def downgrade():
    op.drop_column("profiles", "expected_salary_day")
