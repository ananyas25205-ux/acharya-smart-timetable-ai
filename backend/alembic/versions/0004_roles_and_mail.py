from alembic import op
import sqlalchemy as sa

revision="0004"
down_revision="0003"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column("users",sa.Column("full_name",sa.String(160),nullable=True))
    op.add_column("users",sa.Column("email",sa.String(320),nullable=True))
    op.add_column("users",sa.Column("faculty_id",sa.String(80),sa.ForeignKey("faculty.faculty_id"),nullable=True))
    op.add_column("users",sa.Column("status",sa.String(30),nullable=False,server_default="Active"))
    op.add_column("timetable_versions",sa.Column("approval_note",sa.Text(),nullable=True))
    op.add_column("timetable_versions",sa.Column("submitted_by",sa.String(80),nullable=True))
    op.add_column("timetable_versions",sa.Column("approved_by",sa.String(80),nullable=True))
    op.create_table(
        "mail_profiles",
        sa.Column("owner",sa.String(80),sa.ForeignKey("users.id"),primary_key=True),
        sa.Column("sender_name",sa.String(160),nullable=False),
        sa.Column("sender_email",sa.String(320),nullable=False),
        sa.Column("smtp_host",sa.String(255),nullable=False),
        sa.Column("smtp_port",sa.Integer(),nullable=False),
        sa.Column("use_tls",sa.Boolean(),nullable=False,server_default=sa.text("true")),
        sa.Column("encrypted_password",sa.Text(),nullable=True),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.text("now()")),
    )


def downgrade():
    op.drop_table("mail_profiles")
    for col in ("approved_by","submitted_by","approval_note"):
        op.drop_column("timetable_versions",col)
    for col in ("status","faculty_id","email","full_name"):
        op.drop_column("users",col)
