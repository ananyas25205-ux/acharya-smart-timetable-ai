from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision="0006"
down_revision="0005"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column(
        "faculty",
        sa.Column(
            "qualified_subjects",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade():
    op.drop_column("faculty","qualified_subjects")
