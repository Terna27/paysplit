"""Add recipient metadata, retaining existing accounts and rule references."""
import sqlalchemy as sa
from alembic import op

revision = "72b36c0e513f"
down_revision = "42a891fed2c3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("beneficiaries", sa.Column("category", sa.String(24), nullable=False,
                                             server_default="Other"))
    op.add_column("beneficiaries", sa.Column("narration", sa.String(150)))


def downgrade():
    op.drop_column("beneficiaries", "narration")
    op.drop_column("beneficiaries", "category")
