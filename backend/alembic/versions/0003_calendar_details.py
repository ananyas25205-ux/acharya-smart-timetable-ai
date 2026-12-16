from alembic import op
import sqlalchemy as sa

revision="0003"
down_revision="0002"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column("calendar_events",sa.Column("event_type",sa.String(160),nullable=True))
    op.add_column("calendar_events",sa.Column("external_id",sa.String(500),nullable=True))
    op.add_column("calendar_events",sa.Column("source_timezone",sa.String(100),nullable=True))
    op.create_index("calendar_external_reference","calendar_events",["academic_term_id","external_id"])


def downgrade():
    op.drop_index("calendar_external_reference",table_name="calendar_events")
    for name in ("source_timezone","external_id","event_type"):
        op.drop_column("calendar_events",name)
