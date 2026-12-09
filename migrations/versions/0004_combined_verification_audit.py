"""Add combined speaker + anti-spoofing audit columns to verification_events.

Revision ID: 0004_combined_verification_audit
Revises: 0003_threshold_configs
Create Date: 2026-12-09 16:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0004_combined_verification_audit"
down_revision: Union[str, None] = "0003_threshold_configs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable combined verification audit fields and allow null speaker scores on failure."""
    with op.batch_alter_table("verification_events") as batch_op:
        batch_op.alter_column(
            "similarity_score",
            existing_type=sa.Numeric(7, 6),
            nullable=True,
        )
        batch_op.alter_column(
            "applied_threshold",
            existing_type=sa.Numeric(7, 6),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column(
                "verification_mode",
                sa.String(20),
                nullable=False,
                server_default="speaker_only",
            )
        )
        batch_op.add_column(sa.Column("speaker_decision", sa.String(20), nullable=True))
        batch_op.add_column(sa.Column("antispoof_decision", sa.String(20), nullable=True))
        batch_op.add_column(sa.Column("bonafide_score", sa.Numeric(7, 6), nullable=True))
        batch_op.add_column(sa.Column("spoof_score", sa.Numeric(7, 6), nullable=True))
        batch_op.add_column(sa.Column("final_decision", sa.String(32), nullable=True))
        batch_op.add_column(sa.Column("rejection_reason", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("model_identifiers", sa.JSON(), nullable=True))

    op.create_index(
        "idx_verif_events_mode_time",
        "verification_events",
        ["verification_mode", "created_at"],
    )
    op.create_index(
        "idx_verif_events_final_decision",
        "verification_events",
        ["final_decision", "created_at"],
    )


def downgrade() -> None:
    """Remove combined verification audit columns and indexes."""
    op.drop_index("idx_verif_events_final_decision", table_name="verification_events")
    op.drop_index("idx_verif_events_mode_time", table_name="verification_events")

    with op.batch_alter_table("verification_events") as batch_op:
        batch_op.drop_column("model_identifiers")
        batch_op.drop_column("rejection_reason")
        batch_op.drop_column("final_decision")
        batch_op.drop_column("spoof_score")
        batch_op.drop_column("bonafide_score")
        batch_op.drop_column("antispoof_decision")
        batch_op.drop_column("speaker_decision")
        batch_op.drop_column("verification_mode")
        batch_op.alter_column(
            "applied_threshold",
            existing_type=sa.Numeric(7, 6),
            nullable=False,
        )
        batch_op.alter_column(
            "similarity_score",
            existing_type=sa.Numeric(7, 6),
            nullable=False,
        )
