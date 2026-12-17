"""Widen remark_digest, payload_hash, and ip_address for strict MySQL/TiDB

Revision ID: a1b2c3d4e5f6
Revises: 311014363df1
Create Date: 2026-12-17 16:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f6"
down_revision = "311014363df1"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("complaint_status_history", schema=None) as batch_op:
        batch_op.alter_column(
            "remark_digest",
            existing_type=sa.String(length=66),
            type_=sa.String(length=80),
            existing_nullable=False,
        )

    with op.batch_alter_table("blockchain_records", schema=None) as batch_op:
        batch_op.alter_column(
            "payload_hash",
            existing_type=sa.String(length=66),
            type_=sa.String(length=80),
            existing_nullable=True,
        )

    with op.batch_alter_table("audit_logs", schema=None) as batch_op:
        batch_op.alter_column(
            "ip_address",
            existing_type=sa.String(length=64),
            type_=sa.String(length=128),
            existing_nullable=True,
        )


def downgrade():
    with op.batch_alter_table("audit_logs", schema=None) as batch_op:
        batch_op.alter_column(
            "ip_address",
            existing_type=sa.String(length=128),
            type_=sa.String(length=64),
            existing_nullable=True,
        )

    with op.batch_alter_table("blockchain_records", schema=None) as batch_op:
        batch_op.alter_column(
            "payload_hash",
            existing_type=sa.String(length=80),
            type_=sa.String(length=66),
            existing_nullable=True,
        )

    with op.batch_alter_table("complaint_status_history", schema=None) as batch_op:
        batch_op.alter_column(
            "remark_digest",
            existing_type=sa.String(length=80),
            type_=sa.String(length=66),
            existing_nullable=False,
        )
