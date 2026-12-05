from pathlib import Path
from alembic import op

revision="0002"
down_revision="0001"
branch_labels=None
depends_on=None


def upgrade():
    for statement in Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.drop_table("fixed_sessions")
    op.drop_column("teaching_requirements","min_teaching_days")
    op.drop_column("calendar_events","created_at")
    op.drop_column("calendar_events","updated_at")
