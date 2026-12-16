from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("subjects_subject_type_check", "subjects", type_="check")
    op.create_check_constraint(
        "subjects_subject_type_check",
        "subjects",
        "subject_type IN ('Theory', 'Laboratory', 'Tutorial', 'Elective', 'Project', 'Seminar', 'Placement', 'Mandatory', 'Non-credit', 'NSS')",
    )


def downgrade():
    op.execute("UPDATE subjects SET subject_type='Mandatory' WHERE subject_type='NSS'")
    op.drop_constraint("subjects_subject_type_check", "subjects", type_="check")
    op.create_check_constraint(
        "subjects_subject_type_check",
        "subjects",
        "subject_type IN ('Theory', 'Laboratory', 'Tutorial', 'Elective', 'Project', 'Seminar', 'Placement', 'Mandatory', 'Non-credit')",
    )
