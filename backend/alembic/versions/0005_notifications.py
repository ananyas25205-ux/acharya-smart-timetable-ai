from alembic import op
import sqlalchemy as sa

revision="0005"
down_revision="0004"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column("timetable_versions",sa.Column("approved_at",sa.DateTime(timezone=True),nullable=True))
    op.create_table(
        "notifications",
        sa.Column("id",sa.String(80),primary_key=True),
        sa.Column("recipient_role",sa.String(30),nullable=False),
        sa.Column("title",sa.String(200),nullable=False),
        sa.Column("message",sa.Text(),nullable=False),
        sa.Column("link",sa.String(255),nullable=True),
        sa.Column("version_id",sa.String(80),nullable=True),
        sa.Column("is_read",sa.Boolean(),nullable=False,server_default=sa.text("false")),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.text("now()")),
    )
    op.create_index("notifications_role_unread","notifications",["recipient_role","is_read","created_at"])


def downgrade():
    op.drop_index("notifications_role_unread",table_name="notifications")
    op.drop_table("notifications")
    op.drop_column("timetable_versions","approved_at")
